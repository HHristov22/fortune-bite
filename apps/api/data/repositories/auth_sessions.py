"""Session timestamps and revocation under PostgreSQL locks."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data.models.accounts import LoginSession
from data.projections import optional_scalar
from domain.policies.sessions import IDLE_SECONDS


class SessionRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, uid: UUID, token: bytes, csrf: bytes) -> None:
        # One statement fixes both timestamps, even across a DST change.
        seen = func.statement_timestamp()
        self.db.execute(
            insert(LoginSession).values(
                user_id=uid,
                token_digest=token,
                csrf_digest=csrf,
                created_at=seen,
                last_seen_at=seen,
                expires_at=seen
                + text(":idle * interval '1 second'").bindparams(idle=IDLE_SECONDS),
            )
        )

    def touch(self, sid: UUID) -> bool:
        # An older request may acquire the session lock after a newer one.
        return (
            optional_scalar(
                datetime,
                self.db.scalar(
                    text("""UPDATE sessions SET
              last_seen_at=greatest(last_seen_at,statement_timestamp()),
              expires_at=greatest(last_seen_at,statement_timestamp())+:idle * interval '1 second'
            WHERE id=:s AND revoked_at IS NULL AND expires_at>clock_timestamp()
              AND last_seen_at>clock_timestamp()-:idle * interval '1 second'
            RETURNING last_seen_at"""),
                    {"s": sid, "idle": IDLE_SECONDS},
                ),
            )
            is not None
        )

    def revoke(self, sid: UUID) -> None:
        self.db.execute(
            text("UPDATE sessions SET revoked_at=now() WHERE id=:id"), {"id": sid}
        )

    def revoke_all(self, uid: UUID) -> None:
        self.db.execute(
            text(
                "UPDATE sessions SET revoked_at=now() WHERE user_id=:u AND revoked_at IS NULL"
            ),
            {"u": uid},
        )

    def lock_user(self, uid: UUID) -> None:
        self.db.execute(text("SELECT id FROM users WHERE id=:u FOR UPDATE"), {"u": uid})
