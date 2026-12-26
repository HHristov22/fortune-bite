import hmac
import logging
import secrets
import smtplib
from datetime import timedelta
from email.message import EmailMessage
from uuid import UUID, uuid4

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, BackgroundTasks, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from core import DB, User, configured, digest, engine, env, fail, limit, local, prefix
from models import Account, LoginSession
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


class Register(Names, Address, Avatar):
    pass


class Password(Input):
    password: SecretStr = Field(min_length=8)


class Login(Password):
    identifier: str = Field(min_length=1, max_length=254)


class Verify(Password):
    challenge_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$")


class Confirm(Verify, Names, Avatar):
    pass


class Challenge(BaseModel):
    challenge_id: UUID
    expires_in: int = 600
    retry_after: int = 60


class Identity(BaseModel):
    username: str


class Profile(Identity):
    avatar_id: int = Field(ge=1, le=20)
    id: UUID
    first_name: str
    middle_name: str
    last_name: str
    email: str


def send_code(email, code, purpose):
    subject = "FortuneBite • Код за потвърждение"
    body = f"Кодът ти е {code}. Валиден е 10 минути. Не го споделяй."
    if purpose == "reset":
        subject = "FortuneBite • Нова парола"
        body = f"Кодът за нова парола е {code}. Важи 10 минути. Ако не си поискал промяна, пренебрегни този имейл и не споделяй кода."
    if local and env["MAIL_BACKEND"] == "mailpit":
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = env["SMTP_FROM"], email, subject
        msg.set_content(body)
        with smtplib.SMTP(env["SMTP_HOST"], int(env["SMTP_PORT"]), timeout=5) as smtp:
            smtp.send_message(msg)
    elif not local and env["MAIL_BACKEND"] == "resend":
        if env.get("APP_ENV") != "production" and email not in env.get(
            "PREVIEW_RECIPIENTS", ""
        ).split(","):
            return
        httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": "Bearer " + env["RESEND_API_KEY"]},
            json={
                "from": env["MAIL_FROM"],
                "to": [email],
                "subject": subject,
                "text": body,
            },
            timeout=6,
        ).raise_for_status()
    else:
        raise RuntimeError("mail backend")


def signature(cid, purpose, code):
    return hmac.digest(
        env["OTP_PEPPER"].encode(), f"{cid}:{purpose}:{code}".encode(), "sha256"
    )


def ip(request):
    if env.get("VERCEL"):
        return request.headers.get("x-vercel-forwarded-for", "unknown").split(",")[0]
    return request.client.host if request.client else "unknown"


def deliver_reset(email, code, cid):
    # Avoid exposing mail transport latency, delivery failures or recipients
    # to the anonymous caller. Only this one-time code is revoked on failure.
    try:
        send_code(email, code, "reset")
    except (OSError, smtplib.SMTPException, httpx.HTTPError, RuntimeError, KeyError):
        logging.getLogger("uvicorn.error").warning("password_reset_delivery_failed")
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE otp_challenges SET revoked_at=now() WHERE id=:cid"),
                {"cid": cid},
            )


def start(db, request, email, purpose, background: BackgroundTasks | None = None):
    if not configured():
        fail(
            503,
            "mail_unavailable",
            "Изпращането на кодове по имейл временно не е достъпно.",
        )
    limit(db, "start:" + ip(request), 60, 600)
    limit(db, "email:" + email, 10, 3600)
    limit(db, purpose + ":" + email, 1, 60)
    cid = uuid4()
    code = f"{secrets.randbelow(1000000):06d}"
    params = dict(
        email=email, purpose=purpose, cid=cid, sig=signature(cid, purpose, code)
    )
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:email,0))"), params)
    params["reset_user_id"] = None
    if purpose == "reset":
        params["reset_user_id"] = db.scalar(
            text("SELECT id FROM users WHERE email=:email AND disabled_at IS NULL"),
            params,
        )
        if not params["reset_user_id"]:
            return Challenge(challenge_id=cid)
    db.execute(
        text("""UPDATE otp_challenges SET revoked_at=now() WHERE email=:email AND purpose=:purpose
        AND consumed_at IS NULL AND revoked_at IS NULL"""),
        params,
    )
    db.execute(
        text("""INSERT INTO otp_challenges(id,email,purpose,code_digest,expires_at,reset_user_id)
        VALUES(:cid,:email,:purpose,:sig,now()+interval '10 minutes',:reset_user_id)"""),
        params,
    )
    db.commit()
    if background is not None:
        background.add_task(deliver_reset, email, code, cid)
        return Challenge(challenge_id=cid)
    try:
        send_code(email, code, purpose)
    except (OSError, smtplib.SMTPException, httpx.HTTPError, RuntimeError, KeyError):
        db.execute(
            text("UPDATE otp_challenges SET revoked_at=now() WHERE id=:cid"), params
        )
        db.commit()
        fail(503, "mail", "Не успяхме да изпратим кода. Опитай пак след минута.")
    return Challenge(challenge_id=cid)


@router.post("/auth/reset/start", status_code=202)
def reset_start(
    data: Address, request: Request, db: DB, background: BackgroundTasks
) -> Challenge:
    return start(db, request, data.email, "reset", background)


@router.post("/auth/reset/verify")
def reset_verify(
    data: Verify, request: Request, response: Response, db: DB
) -> Identity:
    return verify(db, request, response, data, "reset")


@router.post("/auth/register/start", status_code=202)
def register_start(data: Register, request: Request, db: DB) -> Challenge:
    return start(db, request, data.email, "register")


def correct_password(account, password):
    stored = account.password_hash if account else None
    try:
        return hasher.verify(stored or dummy_hash, password) and bool(stored)
    except VerifyMismatchError:
        return False


@router.post("/auth/login/start", responses={202: {"model": Challenge}})
def login_start(
    data: Login, request: Request, response: Response, db: DB
) -> Identity | Challenge:
    identifier = data.identifier.strip().lower().removeprefix("@")
    limit(db, "password-ip:" + ip(request), 60, 600)
    limit(db, "password-id:" + identifier, 10, 600)
    field = Account.email if "@" in identifier else Account.username
    account = db.scalar(
        select(Account)
        .where(field == identifier, Account.disabled_at.is_(None))
        .with_for_update()
    )
    valid = correct_password(account, data.password.get_secret_value())
    if not account or (account.password_hash and not valid):
        fail(401, "credentials", "Невалидно име или парола.")
    active = db.scalar(
        text(
            "SELECT last_active_at > clock_timestamp()-interval '168 hours' FROM users WHERE id=:u"
        ),
        {"u": account.id},
    )
    if not account.password_hash or not active:
        email = account.email
        db.commit()
        response.status_code = 202
        return start(db, request, email, "login")
    return issue_session(db, request, response, account)


def verify(db, request, response, data, purpose):
    limit(db, "verify:" + ip(request), 120, 600)
    params = {"id": data.challenge_id, "purpose": purpose}
    row = db.execute(
        text("""SELECT email,code_digest,reset_user_id FROM otp_challenges WHERE id=:id AND purpose=:purpose
        AND revoked_at IS NULL AND consumed_at IS NULL AND attempts<5 AND expires_at>clock_timestamp() FOR UPDATE"""),
        params,
    ).first()
    if not row or not secrets.compare_digest(
        row.code_digest, signature(data.challenge_id, purpose, data.code)
    ):
        if row:
            db.execute(
                text("UPDATE otp_challenges SET attempts=attempts+1 WHERE id=:id"),
                params,
            )
            db.commit()
        fail(422, "invalid_code", "Кодът е невалиден или е изтекъл.")
    db.execute(text("UPDATE otp_challenges SET consumed_at=now() WHERE id=:id"), params)
    if purpose == "register":
        if db.scalar(select(Account.id).where(Account.email == row.email)):
            db.commit()
            fail(409, "email_exists", "Вече имаш профил. Избери „Вход“.")

        hashed = hasher.hash(data.password.get_secret_value())

        def attempt(username):
            return (
                db.scalar(
                    insert(Account)
                    .values(
                        username=username,
                        password_hash=hashed,
                        email=row.email,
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
            reserve_username(data.first_name, data.middle_name, data.last_name, attempt)
        except UsernameUnavailable:
            fail(503, "username", "Опитай отново след малко.")
    account = db.scalar(
        select(Account)
        .where(Account.email == row.email, Account.disabled_at.is_(None))
        .with_for_update()
    )
    if not account:
        db.commit()
        fail(422, "invalid_code", "Входът е неуспешен. Провери профила си.")
    if purpose == "reset":
        if row.reset_user_id != account.id:
            fail(422, "invalid_code", "Кодът е невалиден или е изтекъл.")
        account.password_hash = hasher.hash(data.password.get_secret_value())
        revoke_everywhere(db, account.id)
    if purpose == "login":
        password = data.password.get_secret_value()
        if not account.password_hash:
            account.password_hash = hasher.hash(password)
            revoke_everywhere(db, account.id)
        elif not correct_password(account, password):
            db.commit()
            fail(401, "credentials", "Невалидно име или парола.")
    return issue_session(db, request, response, account)


def issue_session(db, request, response, account):
    account.last_active_at = db.scalar(text("SELECT clock_timestamp()"))
    if request.state.user:
        revoke(db, request.state.user)
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            user_id=account.id,
            token_digest=digest(token),
            csrf_digest=digest(csrf),
            expires_at=account.last_active_at + timedelta(seconds=IDLE_SECONDS),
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
    db.execute(text("SELECT id FROM users WHERE id=:u FOR UPDATE"), {"u": user["id"]})
    seen = db.scalar(
        text("""UPDATE sessions SET last_seen_at=statement_timestamp(),
      expires_at=statement_timestamp()+interval '168 hours'
      WHERE id=:s AND revoked_at IS NULL AND expires_at>clock_timestamp()
      AND last_seen_at>clock_timestamp()-interval '168 hours' RETURNING last_seen_at"""),
        {"s": user["session_id"]},
    )
    if not seen:
        fail(401, "expired", "Сесията изтече.")
    db.execute(
        text(
            "UPDATE users SET last_active_at=greatest(last_active_at,:seen) WHERE id=:u"
        ),
        {"seen": seen, "u": user["id"]},
    )
    cookies(
        response, request.cookies[prefix + "session"], request.cookies[prefix + "csrf"]
    )


@router.post("/auth/register/verify", status_code=201)
def register_verify(
    data: Confirm, request: Request, response: Response, db: DB
) -> Identity:
    return verify(db, request, response, data, "register")


@router.post("/auth/login/verify")
def login_verify(
    data: Verify, request: Request, response: Response, db: DB
) -> Identity:
    return verify(db, request, response, data, "login")


@router.get("/me")
def profile(user: User) -> Profile:
    return Profile.model_validate(user)


@router.patch("/me/avatar")
def change_avatar(data: Avatar, user: User, db: DB) -> Profile:
    row = (
        db.execute(
            text("""UPDATE users SET avatar_id=:avatar WHERE id=:u AND disabled_at IS NULL
        RETURNING id,username,first_name,middle_name,last_name,email,avatar_id"""),
            {"avatar": data.avatar_id, "u": user["id"]},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        fail(401, "expired", "Сесията изтече.")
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
    params = {"u": user["id"], "email": user["email"]}
    # Match the locking order of verification and group ownership changes.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:email,0))"), params)
    db.execute(text("DELETE FROM otp_challenges WHERE email=:email"), params)
    db.execute(
        text("""
        SELECT g.id FROM memberships m JOIN groups g ON g.id=m.group_id
        WHERE m.user_id=:u AND m.status='active' ORDER BY g.id FOR UPDATE OF g,m
    """),
        params,
    ).all()
    account = db.scalar(
        select(Account)
        .where(Account.id == user["id"], Account.disabled_at.is_(None))
        .with_for_update()
    )
    if not account or not correct_password(account, data.password.get_secret_value()):
        fail(403, "credentials", "Паролата е грешна.")
    # A concurrent group creation may have committed while acquiring the account lock.
    if db.scalar(
        text("""
        SELECT 1 FROM memberships m JOIN groups g ON g.id=m.group_id
        WHERE m.user_id=:u AND m.role='owner' AND (g.archived_at IS NULL OR EXISTS(
           SELECT FROM memberships other WHERE other.group_id=g.id
             AND other.user_id<>:u AND other.status='active'
        )) LIMIT 1
    """),
        params,
    ):
        fail(
            409,
            "group_owner",
            "Прехвърли групите с други членове. Ако са архивирани, първо ги възстанови. Архивирай групите, в които си сам.",
        )
    db.execute(text("DELETE FROM event_writers WHERE user_id=:u"), params)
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
        UPDATE memberships SET status='removed',role='member',updated_at=now() WHERE user_id=:u
    """),
        params,
    )
    # Preserve foreign keys held by historical draws without retaining credentials.
    db.execute(
        text("""
        UPDATE users SET disabled_at=clock_timestamp(),last_active_at=NULL,
          username='deleted-'||id::text,email='deleted-'||id::text||'@invalid.invalid',
          first_name='Изтрит',middle_name='—',last_name='профил',avatar_id=1,password_hash=NULL
        WHERE id=:u
    """),
        params,
    )
    db.execute(
        text("UPDATE fortunes SET author_username=NULL WHERE author_id=:u"), params
    )
    clear_cookies(response)
