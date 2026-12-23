import hashlib
import os
import secrets
from pathlib import Path
from typing import Annotated, NoReturn

import anyio
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from sqlalchemy import URL, NullPool, create_engine, make_url, text
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session

env = os.environ
cloud = bool(env.get("VERCEL")) and env.get("VERCEL_ENV") != "development"
if not cloud and env.get("APP_ENV", "development") == "development":
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
local = env.get("APP_ENV") == "development" and not cloud
origin = env.get("APP_ORIGIN", "")
prefix = "" if local else "__Host-"


def database_url(direct=False):
    if local:
        return URL.create(
            "postgresql+psycopg",
            env["POSTGRES_USER"],
            env["POSTGRES_PASSWORD"],
            env["POSTGRES_HOST"],
            int(env["POSTGRES_PORT"]),
            env["POSTGRES_DB"],
        )
    url = make_url(env["DATABASE_URL_UNPOOLED" if direct else "DATABASE_URL"])
    if (
        url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}
        or ("-pooler." in (url.host or "")) == direct
    ):
        raise RuntimeError("Check Neon TLS and pooler configuration")
    return url.set(drivername="postgresql+psycopg")


def unavailable():
    from sqlalchemy.exc import OperationalError

    raise OperationalError(None, None, RuntimeError("Database configuration missing"))


try:
    connection_url = database_url()
    options = {}
except (KeyError, ValueError, RuntimeError, ArgumentError):
    # No local fallback. Liveness stays available until Neon is configured.
    connection_url = "postgresql+psycopg://"
    options = {"creator": unavailable}

engine = create_engine(
    connection_url,
    **options,
    hide_parameters=True,
    connect_args={"connect_timeout": 4, "prepare_threshold": None},
    **(
        {"pool_size": 12, "max_overflow": 12, "pool_pre_ping": True}
        if local
        else {"poolclass": NullPool}
    ),
)


async def get_db():
    # A saturated sync thread pool must never block the release of a row lock.
    # Run teardown on a separate limiter even when all handlers are waiting.
    db = Session(engine)
    teardown = anyio.CapacityLimiter(1)
    try:
        yield db
        await anyio.to_thread.run_sync(db.commit, limiter=teardown)
    finally:
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(db.close, limiter=teardown)


DB = Annotated[Session, Depends(get_db, scope="function")]


def fail(status: int, code: str, message: str) -> NoReturn:
    raise HTTPException(status, {"code": code, "message": message})


def digest(value: str):
    return hashlib.sha256(value.encode()).digest()


def limit(db: Session, key: str, maximum: int, seconds: int):
    # Independent transaction so validation failures count as attempts.
    with engine.begin() as conn:
        hits, retry = conn.execute(
            text("""
        INSERT INTO rate_limits AS r VALUES (:key,1,now()+:seconds*interval '1 second')
        ON CONFLICT(key) DO UPDATE SET
          hits=CASE WHEN r.resets_at<=now() THEN 1 ELSE r.hits+1 END,
          resets_at=CASE WHEN r.resets_at<=now() THEN excluded.resets_at ELSE r.resets_at END
        RETURNING hits,ceil(extract(epoch from resets_at-now()))::integer
        """),
            dict(key=digest(key), seconds=seconds),
        ).one()
    if hits > maximum:
        raise HTTPException(
            429,
            {"code": "rate_limit", "message": "Изчакай малко и опитай отново."},
            headers={"Retry-After": str(max(1, retry))},
        )


def session_user(request: Request, db: DB):
    token = request.cookies.get(prefix + "session")
    if not token:
        return None
    row = (
        db.execute(
            text("""SELECT u.id, u.username, u.email,u.first_name,u.middle_name,u.last_name,
        s.id AS session_id, s.csrf_digest, s.last_seen_at < now()-interval '5 minutes' AS touch
        FROM sessions s JOIN users u ON u.id=s.user_id
        WHERE token_digest=:token AND s.revoked_at IS NULL AND u.disabled_at IS NULL
        AND s.expires_at>now() AND s.last_seen_at>now()-interval '7 days'"""),
            {"token": digest(token)},
        )
        .mappings()
        .first()
    )
    if row and row.touch:
        db.execute(
            text(
                "UPDATE sessions SET last_seen_at=now() WHERE id=:id AND last_seen_at<now()-interval '5 minutes'"
            ),
            {"id": row.session_id},
        )
    return dict(row) if row else None


def protect(request: Request):
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    if (
        not origin
        or request.headers.get("origin") != origin
        or (not local and not origin.startswith("https://"))
    ):
        fail(403, "origin", "Заявката е отказана.")
    if request.cookies.get(prefix + "session"):
        user = request.state.user
        token = request.headers.get("x-csrf-token", "")
        if user and (
            not token
            or token != request.cookies.get(prefix + "csrf")
            or not secrets.compare_digest(user["csrf_digest"], digest(token))
        ):
            fail(403, "csrf", "Презареди страницата и опитай отново.")


def configured():
    if (
        not origin
        or any(len(env.get(k, "")) < 32 for k in ("OTP_PEPPER", "INVITE_PEPPER"))
        or env["OTP_PEPPER"] == env["INVITE_PEPPER"]
    ):
        return False
    if local:
        return env.get("MAIL_BACKEND") == "mailpit"
    return (
        env.get("APP_ENV") in {"preview", "production"}
        and env.get("VERCEL_ENV", env["APP_ENV"]) == env["APP_ENV"]
        and origin.startswith("https://")
        and env.get("MAIL_BACKEND") == "resend"
        and env.get("STORAGE_BACKEND") == "s3"
        and all(env.get(k) for k in ("RESEND_API_KEY", "MAIL_FROM", "S3_BUCKET"))
        and (env["APP_ENV"] != "preview" or bool(env.get("PREVIEW_RECIPIENTS")))
    )


def authenticate(request: Request, db: DB):
    if not configured():
        fail(503, "configuration", "Услугата не е готова.")
    request.state.user = session_user(request, db)
    protect(request)
    # Release the session lookup connection before dispatching the sync endpoint.
    db.commit()


def current_user(request: Request):
    if not request.state.user:
        fail(401, "unauthorized", "Влез в профила си.")
    return request.state.user


User = Annotated[dict, Depends(current_user)]
