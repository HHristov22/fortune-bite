"""PostgreSQL connection, function-scoped transaction and rate counters."""

from contextlib import asynccontextmanager, nullcontext
from typing import TypedDict

import anyio
from sqlalchemy import URL, Connection, create_engine, make_url, text
from sqlalchemy.exc import ArgumentError, OperationalError
from sqlalchemy.orm import Session

from config.settings import env, local, origin
from data.mail.delivery import cloud_mail_ready, local_gmail_enabled
from data.projections import project, project_optional
from domain.errors import DomainError, ErrorKind
from domain.identity import SessionUser
from domain.policies.sessions import IDLE_SECONDS
from domain.security import digest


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
    raise OperationalError(None, None, RuntimeError("Database configuration missing"))


try:
    connection_url = database_url()
    options = {}
except (KeyError, ValueError, RuntimeError, ArgumentError):
    # No local fallback. Liveness stays available until Neon is configured.
    connection_url = "postgresql+psycopg://"
    options = {"creator": unavailable}


def build_engine(*, bounded: bool):
    return create_engine(
        connection_url,
        **options,
        hide_parameters=True,
        connect_args={"connect_timeout": 4, "prepare_threshold": None},
        # Reuse a few TLS connections per warm function. Neon still handles
        # transaction pooling. Probe on checkout after a freeze or idle disconnect.
        pool_pre_ping=True,
        pool_size=4 if bounded else 12,
        max_overflow=4 if bounded else 12,
        pool_timeout=4 if bounded else 30,
        pool_recycle=300 if bounded else -1,
        pool_use_lifo=True,
    )


engine = build_engine(bounded=not local)


@asynccontextmanager
async def get_db(*, read_only: bool = False):
    # A saturated sync thread pool must never block the release of a row lock.
    # Run teardown on a separate limiter even when all handlers are waiting.
    db = Session(engine)
    teardown = anyio.CapacityLimiter(1)
    try:
        yield db
        if not read_only and db.in_transaction():
            await anyio.to_thread.run_sync(db.commit, limiter=teardown)
    finally:
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(db.close, limiter=teardown)


class _RateHit(TypedDict):
    hits: int
    retry: int


def _record_hit(db: Session | Connection, key: str, seconds: int) -> _RateHit:
    row = (
        db.execute(
            text("""
        INSERT INTO rate_limits AS r VALUES (:key,1,now()+:seconds*interval '1 second')
        ON CONFLICT(key) DO UPDATE SET
          hits=CASE WHEN r.resets_at<=now() THEN 1 ELSE r.hits+1 END,
          resets_at=CASE WHEN r.resets_at<=now() THEN excluded.resets_at ELSE r.resets_at END
        RETURNING hits,ceil(extract(epoch from resets_at-now()))::integer AS retry
        """),
            dict(key=digest(key), seconds=seconds),
        )
        .mappings()
        .one()
    )
    return project(_RateHit, row)


def _check_limit(maximum: int, hits: int, retry: int) -> None:
    if hits > maximum:
        raise DomainError(
            ErrorKind.RATE_LIMITED,
            {"code": "rate_limit", "message": "Изчакай малко и опитай отново."},
            retry_after=max(1, retry),
        )


def limit(db: Session, key: str, maximum: int, seconds: int) -> None:
    # Independent transaction so validation failures count as attempts.
    with engine.begin() as conn:
        hit = _record_hit(conn, key, seconds)
    _check_limit(maximum, **hit)


def consume_limit(db: Session, key: str, maximum: int, seconds: int) -> None:
    """Charge only committed work, using the caller's existing transaction."""
    _check_limit(maximum, **_record_hit(db, key, seconds))


def session_user(token: str | None, db: Session) -> SessionUser | None:
    if not token:
        return None
    # Release the lookup connection before dispatching the sync endpoint.
    # If the caller already owns a transaction, leave its lifecycle to the caller.
    scope = nullcontext(db) if db.in_transaction() else Session(db.get_bind())
    with scope as lookup:
        row = (
            lookup.execute(
                text("""SELECT u.id, u.username, u.avatar_id, u.email, u.gender, u.email_verified, u.first_name,u.middle_name,u.last_name,
            u.recovery_key_digest IS NOT NULL AS has_recovery_key, s.id AS session_id, s.csrf_digest
            FROM sessions s JOIN users u ON u.id=s.user_id
            WHERE token_digest=:token AND s.revoked_at IS NULL AND u.disabled_at IS NULL
            AND s.expires_at>clock_timestamp() AND s.last_seen_at>clock_timestamp()-:idle * interval '1 second'"""),
                {"token": digest(token), "idle": IDLE_SECONDS},
            )
            .mappings()
            .first()
        )
        return project_optional(SessionUser, row)


def configured(*, require_mail=True):
    if not origin or len(env.get("INVITE_PEPPER", "")) < 32:
        return False
    if require_mail and (
        len(env.get("OTP_PEPPER", "")) < 32 or env["OTP_PEPPER"] == env["INVITE_PEPPER"]
    ):
        return False
    if local:
        return (
            not require_mail
            or env.get("MAIL_BACKEND") == "mailpit"
            or (local_gmail_enabled() and cloud_mail_ready())
        )
    return (
        env.get("APP_ENV") in {"preview", "production"}
        and env.get("VERCEL_ENV", env["APP_ENV"]) == env["APP_ENV"]
        and origin.startswith("https://")
        and env.get("STORAGE_BACKEND") == "s3"
        and bool(env.get("S3_BUCKET"))
        and (
            not require_mail
            or (
                env.get("MAIL_BACKEND") in {"resend", "gmail"}
                and cloud_mail_ready()
                and (env["APP_ENV"] != "preview" or bool(env.get("PREVIEW_RECIPIENTS")))
            )
        )
    )


def revision():
    with engine.connect() as conn:
        return conn.scalar(text("SELECT version_num FROM alembic_version"))
