import hmac
import secrets
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from uuid import UUID, uuid4

import httpx
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from core import DB, User, digest, env, fail, limit, local, prefix
from models import Account, LoginSession
from username import UsernameUnavailable, normalize_name, reserve_username

router = APIRouter()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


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


class Register(Names, Address):
    pass


class Verify(Input):
    challenge_id: UUID
    code: str = Field(pattern=r"^[0-9]{6}$")


class Confirm(Verify, Names):
    pass


class Challenge(BaseModel):
    challenge_id: UUID
    expires_in: int = 600
    retry_after: int = 60


class Identity(BaseModel):
    username: str


class Profile(Identity):
    id: UUID
    first_name: str
    middle_name: str
    last_name: str
    email: str


def send_code(email, code):
    subject = "FortuneBite • Код за потвърждение"
    body = f"Кодът ти е {code}. Валиден е 10 минути. Не го споделяй."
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


def start(db, request, email, purpose):
    limit(db, "start:" + ip(request), 60, 600)
    limit(db, "email:" + email, 10, 3600)
    limit(db, purpose + ":" + email, 1, 60)
    cid = uuid4()
    code = f"{secrets.randbelow(1000000):06d}"
    params = dict(
        email=email, purpose=purpose, cid=cid, sig=signature(cid, purpose, code)
    )
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:email,0))"), params)
    db.execute(
        text("""UPDATE otp_challenges SET revoked_at=now() WHERE email=:email AND purpose=:purpose
        AND consumed_at IS NULL AND revoked_at IS NULL"""),
        params,
    )
    db.execute(
        text("""INSERT INTO otp_challenges(id,email,purpose,code_digest,expires_at)
        VALUES(:cid,:email,:purpose,:sig,now()+interval '10 minutes')"""),
        params,
    )
    db.commit()
    # Identical delivery path, including unknown login addresses.
    try:
        send_code(email, code)
    except (OSError, smtplib.SMTPException, httpx.HTTPError, RuntimeError, KeyError):
        db.execute(
            text("UPDATE otp_challenges SET revoked_at=now() WHERE id=:cid"), params
        )
        db.commit()
        fail(503, "mail", "Не успяхме да изпратим кода. Опитай пак след минута.")
    return Challenge(challenge_id=cid)


@router.post("/auth/register/start", status_code=202)
def register_start(data: Register, request: Request, db: DB) -> Challenge:
    return start(db, request, data.email, "register")


@router.post("/auth/login/start", status_code=202)
def login_start(data: Address, request: Request, db: DB) -> Challenge:
    return start(db, request, data.email, "login")


def verify(db, request, response, data, purpose):
    limit(db, "verify:" + ip(request), 120, 600)
    params = {"id": data.challenge_id, "purpose": purpose}
    row = db.execute(
        text("""SELECT email,code_digest FROM otp_challenges WHERE id=:id AND purpose=:purpose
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

        def attempt(username):
            return (
                db.scalar(
                    insert(Account)
                    .values(
                        username=username,
                        email=row.email,
                        first_name=data.first_name,
                        middle_name=data.middle_name,
                        last_name=data.last_name,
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
        select(Account).where(Account.email == row.email, Account.disabled_at.is_(None))
    )
    if not account:
        db.commit()
        fail(422, "invalid_code", "Входът е неуспешен. Провери профила си.")
    if request.state.user:
        revoke(db, request.state.user)
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            user_id=account.id,
            token_digest=digest(token),
            csrf_digest=digest(csrf),
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
    )
    for key, value in (("session", token), ("csrf", csrf)):
        response.set_cookie(
            prefix + key,
            value,
            max_age=2592000,
            secure=not local,
            httponly=key == "session",
            samesite="lax",
        )
    return Identity(username=account.username)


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


def revoke(db, user):
    db.execute(
        text("UPDATE sessions SET revoked_at=now() WHERE id=:id"),
        {"id": user["session_id"]},
    )


@router.post("/auth/logout", status_code=204)
def logout(user: User, db: DB, response: Response):
    revoke(db, user)
    for name in ("session", "csrf"):
        response.delete_cookie(
            prefix + name, secure=not local, httponly=name == "session"
        )
