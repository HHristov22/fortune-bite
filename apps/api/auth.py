import hmac
import logging
import secrets
import smtplib
from typing import Literal
from uuid import UUID, uuid4

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, BackgroundTasks, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from core import DB, User, configured, digest, engine, env, fail, limit, local, prefix
from mail_delivery import deliver
from mail_template import Recipient, code_letter
from models import Account, LoginSession
from ownership import pass_ownership
from username import UsernameUnavailable, normalize_name, reserve_username

router = APIRouter()
hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
IDLE_SECONDS = 7 * 24 * 3600


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Avatar(Input):
    avatar_id: int = Field(strict=True, ge=1, le=20)


class Names(Input):
    first_name: str = Field(max_length=100)
    middle_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)

    @field_validator("first_name", "middle_name", "last_name")
    @classmethod
    def clean(cls, v):
        return normalize_name(v)


class Address(Input):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def clean_email(cls, v):
        try:
            return validate_email(
                v.strip().lower(),
                check_deliverability=False,
                test_environment=local,
                allow_smtputf8=False,
            ).normalized
        except EmailNotValidError as exc:
            raise ValueError("email") from exc


class Password(Input):
    password: SecretStr = Field(min_length=8)


class Details(Address):
    gender: Literal["male", "female"]


class Signup(Names, Avatar, Details):
    pass


class Login(Password):
    identifier: str = Field(min_length=1, max_length=254)


class Confirmation(Input):
    challenge_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$")


class Register(Signup, Confirmation, Password):
    pass


class Verify(Confirmation, Password):
    pass


class RecoveryKey(BaseModel):
    recovery_key: str


class Recover(Login):
    recovery_key: SecretStr = Field(min_length=1, max_length=128)


class Challenge(BaseModel):
    challenge_id: UUID
    expires_in: int = 600
    retry_after: int = 60


class SignupChallenge(Challenge):
    test_mail: bool


class Identity(BaseModel):
    username: str


class Profile(Identity):
    avatar_id: int = Field(ge=1, le=20)
    id: UUID
    first_name: str
    middle_name: str
    last_name: str
    email: str | None
    email_verified: bool
    has_recovery_key: bool
    gender: Literal["male", "female"] | None


def send_code(email, code, recipient: Recipient | None):
    deliver(email, code_letter(code, recipient), local=local)


def signature(cid, code, purpose="reset"):
    return hmac.digest(
        env["OTP_PEPPER"].encode(), f"{cid}:{purpose}:{code}".encode(), "sha256"
    )


def ip(request):
    if env.get("VERCEL"):
        return request.headers.get("x-vercel-forwarded-for", "unknown").split(",")[0]
    return request.client.host if request.client else "unknown"


def deliver_code(email, code, cid, recipient: Recipient | None, purpose):
    # Reset and release keep a neutral response. Registration can report a
    # delivery problem before displaying its mandatory code step.
    try:
        if purpose == "reset":
            send_code(email, code, recipient)
        else:
            deliver(email, code_letter(code, recipient, purpose=purpose), local=local)
        return True
    except (OSError, smtplib.SMTPException, httpx.HTTPError, RuntimeError, KeyError):
        logging.getLogger("uvicorn.error").warning("code_delivery_failed")
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE otp_challenges SET revoked_at=now() WHERE id=:cid"),
                {"cid": cid},
            )
        return False


def revoke_codes(db, uid, *, releasing=None):
    db.execute(
        text("""UPDATE otp_challenges SET revoked_at=now() WHERE reset_user_id=:uid
        AND (cast(:releasing AS boolean) IS NULL OR (release_binding IS NOT NULL)=:releasing)
        AND consumed_at IS NULL AND revoked_at IS NULL"""),
        {"uid": uid, "releasing": releasing},
    )


def issue_code(db, background, account, *, confirm_email=False, binding=None):
    cid = uuid4()
    code = f"{secrets.randbelow(1000000):06d}"
    purpose = "release" if binding else "confirm" if confirm_email else "reset"
    sig = signature(cid, code, purpose)
    # A release request never invalidates an owner's confirmation or reset code.
    revoke_codes(db, account.id, releasing=binding is not None)
    db.execute(
        text("""INSERT INTO otp_challenges(id,code_digest,expires_at,reset_user_id,release_binding)
        VALUES(:cid,:sig,now()+interval '10 minutes',:uid,:binding)"""),
        dict(cid=cid, sig=sig, uid=account.id, binding=binding),
    )
    background.add_task(
        deliver_code,
        account.email,
        code,
        cid,
        # A mistyped, unconfirmed address may belong to somebody else.
        Recipient(account.first_name, account.avatar_id)
        if account.email_verified or confirm_email
        else None,
        purpose,
    )
    db.commit()
    return Challenge(challenge_id=cid)


@router.post("/auth/reset/start", status_code=202)
def reset_start(
    data: Address, request: Request, db: DB, background: BackgroundTasks
) -> Challenge:
    if not configured():
        fail(
            503,
            "mail_unavailable",
            "В момента не можем да изпратим код за смяна на паролата.",
        )
    email = data.email
    limit(db, "start:" + ip(request), 60, 600)
    limit(db, "reset-hour:" + email, 10, 3600)
    limit(db, "reset:" + email, 1, 60)
    account = db.scalar(
        select(Account)
        .where(
            Account.email == email,
            Account.disabled_at.is_(None),
        )
        .with_for_update()
    )
    if not account:
        return Challenge(challenge_id=uuid4())
    return issue_code(db, background, account)


def invalid_code():
    fail(
        422,
        "invalid_code",
        "Кодът е грешен или вече не важи. Провери го или поискай нов.",
    )


def consume_code(data, db, *, confirm_for=None, binding=None):
    if not configured():
        fail(503, "mail_unavailable", "В момента не можем да потвърдим кода.")
    # Always lock the account before the challenge, as in issue_code and deletion.
    uid = db.scalar(
        text("SELECT reset_user_id FROM otp_challenges WHERE id=:id"),
        {"id": data.challenge_id},
    )
    if not uid or (confirm_for is not None and uid != confirm_for):
        invalid_code()
    account = db.scalar(
        select(Account)
        .where(
            Account.id == uid,
            Account.disabled_at.is_(None),
            Account.email.is_not(None),
        )
        .with_for_update()
    )
    if not account or (
        account.email_verified and (confirm_for is not None or binding is not None)
    ):
        invalid_code()
    params = {"id": data.challenge_id, "uid": uid}
    row = db.execute(
        text("""SELECT code_digest,release_binding FROM otp_challenges WHERE id=:id AND reset_user_id=:uid
        AND revoked_at IS NULL AND consumed_at IS NULL AND attempts<5 AND expires_at>clock_timestamp() FOR UPDATE"""),
        params,
    ).first()
    if not row or not secrets.compare_digest(
        row.release_binding or b"", binding or b""
    ):
        invalid_code()
    purpose = (
        "release" if binding else "confirm" if confirm_for is not None else "reset"
    )
    if not secrets.compare_digest(
        row.code_digest, signature(data.challenge_id, data.code, purpose)
    ):
        db.execute(
            text("UPDATE otp_challenges SET attempts=attempts+1 WHERE id=:id"),
            params,
        )
        db.commit()
        invalid_code()
    db.execute(text("UPDATE otp_challenges SET consumed_at=now() WHERE id=:id"), params)
    return account


@router.post("/auth/reset/verify")
def reset_verify(
    data: Verify, request: Request, response: Response, db: DB
) -> Identity:
    limit(db, "verify:" + ip(request), 120, 600)
    account = consume_code(data, db)
    # Only a consumed reset challenge proves mailbox access. Password rotation,
    # verification, revoking other codes/keys and logging out commit together.
    account.email_verified = True
    return reset_credentials(db, request, response, account, data.password)


@router.post("/me/email/start", status_code=202)
def request_confirmation(
    data: Password, user: User, db: DB, background: BackgroundTasks
) -> Challenge:
    if not configured():
        fail(503, "mail_unavailable", "В момента не можем да изпратим код.")
    limit(db, f"confirm:{user['id']}", 1, 60)
    if user["email"]:
        limit(db, "email:" + user["email"], 10, 3600)
    account = check_owner(db, user, data.password)
    if account.email_verified or not account.email or account.email != user["email"]:
        fail(409, "confirmation", "Провери имейла в профила си.")
    return issue_code(db, background, account, confirm_email=True)


@router.post("/me/email/verify")
def confirm_address(data: Confirmation, user: User, db: DB) -> Profile:
    limit(db, f"confirm-code:{user['id']}", 15, 600)
    account = consume_code(data, db, confirm_for=user["id"])
    account.recovery_key_digest = None
    revoke_codes(db, account.id)
    account.email_verified = True
    return Profile.model_validate(account, from_attributes=True)


class ReleaseAddress(Confirmation, Address):
    pass


@router.post("/auth/email-release/start", status_code=202)
def release_start(
    data: Address,
    request: Request,
    response: Response,
    db: DB,
    background: BackgroundTasks,
) -> Challenge:
    if not configured():
        fail(503, "mail_unavailable", "В момента не можем да изпратим код.")
    limit(db, "release-ip:" + ip(request), 15, 600)
    limit(db, "release:" + data.email, 1, 60)
    limit(db, "release-hour:" + data.email, 5, 3600)
    nonce = secrets.token_urlsafe(32)
    response.set_cookie(
        prefix + "release",
        nonce,
        max_age=600,
        secure=not local,
        httponly=True,
        samesite="strict",
    )
    account = db.scalar(
        select(Account)
        .where(
            Account.email == data.email,
            Account.email_verified.is_(False),
            Account.disabled_at.is_(None),
        )
        .with_for_update()
    )
    if not account:
        return Challenge(challenge_id=uuid4())
    return issue_code(db, background, account, binding=digest(nonce + ":" + data.email))


@router.post("/auth/email-release/verify", status_code=204)
def release_verify(data: ReleaseAddress, request: Request, response: Response, db: DB):
    limit(db, "release-verify:" + ip(request), 60, 600)
    nonce = request.cookies.get(prefix + "release")
    if not nonce:
        invalid_code()
    account = consume_code(data, db, binding=digest(nonce + ":" + data.email))
    if account.email != data.email:
        invalid_code()
    # A release code only detaches the address. It never authenticates the
    # caller. Revoke any pending password reset before the address is reused.
    revoke_codes(db, account.id)
    account.email = None
    response.delete_cookie(
        prefix + "release", secure=not local, httponly=True, samesite="strict"
    )


def email_taken():
    fail(
        409,
        "email",
        "Този имейл вече се използва. Влез в профила си или избери друг имейл.",
    )


def email_conflict(exc):
    if (
        getattr(exc.orig, "sqlstate", None) == "23505"
        and exc.orig.diag.constraint_name == "users_email_key"
    ):
        email_taken()
    raise exc


def signup_binding(email):
    return hmac.digest(env["OTP_PEPPER"].encode(), f"signup:{email}".encode(), "sha256")


@router.post("/auth/register/start", status_code=202)
def register_start(data: Signup, request: Request, db: DB) -> SignupChallenge:
    if not configured():
        fail(
            503,
            "mail_unavailable",
            "В момента не можем да изпратим код за регистрация.",
        )
    limit(db, "register-ip:" + ip(request), 60, 600)
    if db.scalar(select(Account.id).where(Account.email == data.email)):
        email_taken()
    db.commit()
    limit(db, "register-hour:" + data.email, 10, 3600)
    limit(db, "register:" + data.email, 1, 60)
    binding = signup_binding(data.email)
    cid = uuid4()
    code = f"{secrets.randbelow(1000000):06d}"
    db.execute(
        text("""UPDATE otp_challenges SET revoked_at=now()
        WHERE signup_binding=:binding AND consumed_at IS NULL AND revoked_at IS NULL"""),
        {"binding": binding},
    )
    db.execute(
        text("""INSERT INTO otp_challenges(id,code_digest,expires_at,signup_binding)
        VALUES(:cid,:sig,now()+interval '10 minutes',:binding)"""),
        dict(cid=cid, sig=signature(cid, code, "register"), binding=binding),
    )
    db.commit()
    if not deliver_code(
        data.email, code, cid, Recipient(data.first_name, data.avatar_id), "register"
    ):
        fail(
            503,
            "mail_unavailable",
            "Не успяхме да изпратим кода. Опитай отново след минута.",
        )
    return SignupChallenge(
        challenge_id=cid, test_mail=local and env.get("MAIL_BACKEND") == "mailpit"
    )


@router.post("/auth/register", status_code=201)
def register(data: Register, request: Request, response: Response, db: DB) -> Identity:
    if not configured():
        fail(503, "mail_unavailable", "В момента не можем да потвърдим кода.")
    limit(db, "register-verify:" + ip(request), 120, 600)
    params = {"id": data.challenge_id, "binding": signup_binding(data.email)}
    stored = db.scalar(
        text("""SELECT code_digest FROM otp_challenges
        WHERE id=:id AND signup_binding=:binding AND revoked_at IS NULL AND consumed_at IS NULL
          AND attempts<5 AND expires_at>clock_timestamp() FOR UPDATE"""),
        params,
    )
    if stored is None:
        invalid_code()
    if not secrets.compare_digest(
        stored, signature(data.challenge_id, data.code, "register")
    ):
        db.execute(
            text("UPDATE otp_challenges SET attempts=attempts+1 WHERE id=:id"), params
        )
        db.commit()
        invalid_code()
    # Account, code consumption and first session must commit together.
    db.execute(text("UPDATE otp_challenges SET consumed_at=now() WHERE id=:id"), params)
    hashed = hasher.hash(data.password.get_secret_value())

    def attempt(username):
        return (
            db.scalar(
                insert(Account)
                .values(
                    username=username,
                    gender=data.gender,
                    email=data.email,
                    email_verified=True,
                    password_hash=hashed,
                    first_name=data.first_name,
                    middle_name=data.middle_name,
                    last_name=data.last_name,
                    avatar_id=data.avatar_id,
                )
                .on_conflict_do_nothing(index_elements=["username"])
                .returning(Account.id)
            )
            is not None
        )

    try:
        username = reserve_username(
            data.first_name, data.middle_name, data.last_name, attempt
        )
    except IntegrityError as exc:
        email_conflict(exc)
    except UsernameUnavailable:
        fail(503, "username", "Опитай отново след малко.")
    account = db.scalar(select(Account).where(Account.username == username))
    return issue_session(db, request, response, account)


def correct_password(account, password):
    stored = account.password_hash if account else None
    try:
        return hasher.verify(stored or dummy_hash, password) and bool(stored)
    except VerifyMismatchError:
        return False


def account_for_auth(db, request, identifier: str, purpose: str) -> Account | None:
    value = identifier.strip().lower()
    limit(db, purpose + "-ip:" + ip(request), 60, 600)
    if purpose == "password" and "@" in value and not value.startswith("@"):
        # Both login identifiers must share the same attempt budget,
        # even with mixed case or @ prefixes.
        try:
            email = Address(email=value).email
        except ValueError:
            limit(db, purpose + "-id:" + value, 10, 600)
            return None
        match = Account.email == email
        # Release this connection before limit() opens its own transaction.
        with db.begin():
            username = db.scalar(select(Account.username).where(match))
        limit(db, purpose + "-id:" + (username or email), 10, 600)
    else:
        username = value.removeprefix("@")
        limit(db, purpose + "-id:" + username, 10, 600)
        if not username.isascii() or not username.isalnum():
            return None
        match = Account.username == username
    return db.scalar(
        select(Account).where(match, Account.disabled_at.is_(None)).with_for_update()
    )


@router.post("/auth/login")
def login(data: Login, request: Request, response: Response, db: DB) -> Identity:
    account = account_for_auth(db, request, data.identifier, "password")
    if not correct_password(account, data.password.get_secret_value()):
        fail(401, "credentials", "Грешно потребителско име, имейл или парола.")
    return issue_session(db, request, response, account)


def check_owner(db, user, password):
    limit(db, f"profile-password:{user['id']}", 10, 600)
    account = db.scalar(
        select(Account)
        .where(Account.id == user["id"], Account.disabled_at.is_(None))
        .with_for_update()
    )
    if not account or not correct_password(account, password.get_secret_value()):
        fail(403, "credentials", "Паролата е грешна.")
    return account


class EditProfile(Details, Password):
    pass


@router.patch("/me/profile")
def edit_profile(data: EditProfile, user: User, db: DB) -> Profile:
    account = check_owner(db, user, data.password)
    if data.email != account.email:
        if account.email_verified:
            fail(409, "verified_email", "Този имейл вече е потвърден.")
        revoke_codes(db, account.id)
        account.email = data.email
    account.gender = data.gender
    try:
        db.flush()
    except IntegrityError as exc:
        email_conflict(exc)
    return Profile.model_validate(account, from_attributes=True)


@router.post("/me/recovery-key")
def new_recovery_key(data: Password, user: User, db: DB) -> RecoveryKey:
    limit(db, f"key-issue:{user['id']}", 5, 600)
    account = check_owner(db, user, data.password)
    if account.email_verified:
        fail(
            409,
            "verified_email",
            "Можеш да смениш паролата си чрез потвърдения си имейл.",
        )
    key = secrets.token_urlsafe(32)
    account.recovery_key_digest = digest(key)
    return RecoveryKey(recovery_key=key)


@router.post("/auth/recover")
def recover(data: Recover, request: Request, response: Response, db: DB) -> Identity:
    account = account_for_auth(db, request, data.identifier, "recover")
    expected = (
        account.recovery_key_digest if account and not account.email_verified else None
    )
    provided = digest(data.recovery_key.get_secret_value().strip())
    if not secrets.compare_digest(expected or bytes(32), provided) or not expected:
        fail(
            422,
            "invalid_recovery",
            "Провери потребителското име и ключа за възстановяване.",
        )
    return reset_credentials(db, request, response, account, data.password)


def reset_credentials(db, request, response, account, password):
    account.recovery_key_digest = None
    account.password_hash = hasher.hash(password.get_secret_value())
    revoke_codes(db, account.id)
    revoke_everywhere(db, account.id)
    return issue_session(db, request, response, account)


def issue_session(db, request, response, account):
    if request.state.user:
        revoke(db, request.state.user)
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    # One database statement fixes both timestamps, even across a DST change.
    seen = func.statement_timestamp()
    db.execute(
        insert(LoginSession).values(
            user_id=account.id,
            token_digest=digest(token),
            csrf_digest=digest(csrf),
            created_at=seen,
            last_seen_at=seen,
            expires_at=seen + text("interval '168 hours'"),
        )
    )
    cookies(response, token, csrf)
    return Identity(username=account.username)


def cookies(response, token, csrf):
    for key, value in (("session", token), ("csrf", csrf)):
        response.set_cookie(
            prefix + key,
            value,
            max_age=IDLE_SECONDS,
            secure=not local,
            httponly=key == "session",
            samesite="lax",
        )


@router.post("/auth/activity", status_code=204)
def activity(request: Request, response: Response, user: User, db: DB):
    # An older request may acquire the session lock after a newer one.
    seen = db.scalar(
        text("""UPDATE sessions SET
          last_seen_at=greatest(last_seen_at,statement_timestamp()),
          expires_at=greatest(last_seen_at,statement_timestamp())+interval '168 hours'
        WHERE id=:s AND revoked_at IS NULL AND expires_at>clock_timestamp()
          AND last_seen_at>clock_timestamp()-interval '168 hours'
        RETURNING last_seen_at"""),
        {"s": user["session_id"]},
    )
    if not seen:
        fail(401, "expired", "Сесията ти изтече. Влез отново.")
    cookies(
        response, request.cookies[prefix + "session"], request.cookies[prefix + "csrf"]
    )


@router.get("/me")
def profile(user: User) -> Profile:
    return Profile.model_validate(user)


@router.patch("/me/avatar")
def change_avatar(data: Avatar, user: User, db: DB) -> Profile:
    row = (
        db.execute(
            text("""UPDATE users SET avatar_id=:avatar WHERE id=:u AND disabled_at IS NULL
        RETURNING id,username,first_name,middle_name,last_name,email,avatar_id,gender,email_verified,
        recovery_key_digest IS NOT NULL AS has_recovery_key"""),
            {"avatar": data.avatar_id, "u": user["id"]},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        fail(401, "expired", "Сесията ти изтече. Влез отново.")
    return Profile.model_validate(row)


def revoke(db, user):
    db.execute(
        text("UPDATE sessions SET revoked_at=now() WHERE id=:id"),
        {"id": user["session_id"]},
    )


@router.post("/auth/logout", status_code=204)
def logout(user: User, db: DB, response: Response):
    revoke(db, user)
    clear_cookies(response)


def clear_cookies(response):
    for name in ("session", "csrf"):
        response.delete_cookie(
            prefix + name, secure=not local, httponly=name == "session"
        )


def revoke_everywhere(db, user_id):
    db.execute(
        text(
            "UPDATE sessions SET revoked_at=now() WHERE user_id=:u AND revoked_at IS NULL"
        ),
        {"u": user_id},
    )


@router.post("/auth/logout-all", status_code=204)
def logout_all(user: User, db: DB, response: Response):
    db.execute(text("SELECT id FROM users WHERE id=:u FOR UPDATE"), {"u": user["id"]})
    revoke_everywhere(db, user["id"])
    clear_cookies(response)


@router.delete("/me", status_code=204)
def delete_account(data: Password, user: User, db: DB, response: Response):
    limit(db, f"close-account:{user['id']}", 5, 600)
    params = {"u": user["id"]}
    # Lock tables in stable order, then memberships, then the account. A transfer
    # waiting on another departure must see its newly assigned role.
    locked_groups = set(
        db.scalars(
            text("""SELECT g.id FROM memberships m JOIN groups g ON g.id=m.group_id
        WHERE m.user_id=:u AND m.status='active' ORDER BY g.id FOR NO KEY UPDATE OF g"""),
            params,
        )
    )
    db.execute(
        text("""SELECT group_id FROM memberships
        WHERE user_id=:u AND status='active' ORDER BY group_id FOR UPDATE"""),
        params,
    ).all()
    account = db.scalar(
        select(Account)
        .where(Account.id == user["id"], Account.disabled_at.is_(None))
        .with_for_update()
    )
    if not account or not correct_password(account, data.password.get_secret_value()):
        fail(403, "credentials", "Паролата е грешна.")
    # A new membership may have committed between the first two locks.
    active = db.execute(
        text("""SELECT g.id,g.archived_at,m.role FROM memberships m JOIN groups g ON g.id=m.group_id
        WHERE m.user_id=:u AND m.status='active' ORDER BY g.id"""),
        params,
    ).all()
    if any(row.id not in locked_groups for row in active):
        fail(409, "membership_changed", "Трапезите ти се промениха. Опитай отново.")
    for row in active:
        if row.role == "owner":
            pass_ownership(db, row.id, user["id"], archived=row.archived_at is not None)
    db.execute(text("DELETE FROM fortune_proposals WHERE user_id=:u"), params)
    db.execute(text("DELETE FROM otp_challenges WHERE reset_user_id=:u"), params)
    db.execute(text("DELETE FROM sessions WHERE user_id=:u"), params)
    db.execute(
        text("DELETE FROM personal_invites WHERE user_id=:u OR invited_by=:u"), params
    )
    db.execute(
        text(
            "UPDATE invites SET revoked_at=now() WHERE created_by=:u AND revoked_at IS NULL"
        ),
        params,
    )
    db.execute(
        text("""
        UPDATE memberships SET status='removed',role='member',updated_at=now()
        WHERE user_id=:u AND status='active'
    """),
        params,
    )
    # Preserve foreign keys held by historical draws without retaining credentials.
    db.execute(
        text("""
        UPDATE users SET disabled_at=clock_timestamp(),
          username='deleted-'||id::text,email=NULL,email_verified=false,gender=NULL,recovery_key_digest=NULL,
          first_name='Изтрит',middle_name='—',last_name='профил',avatar_id=1,password_hash=NULL
        WHERE id=:u
    """),
        params,
    )
    clear_cookies(response)
