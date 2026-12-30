"""Challenge expiry, lookup and one-time consumption in PostgreSQL."""

from typing import TypedDict
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from data.projections import optional_scalar, project_optional


class _PendingChallenge(TypedDict):
    code_digest: bytes
    release_binding: bytes | None


class ChallengeRepository:
    def __init__(self, db: Session):
        self.db = db

    def revoke_undelivered(self, cid: UUID) -> None:
        self.db.execute(
            text("""UPDATE otp_challenges SET revoked_at=now() WHERE id=:cid
            AND consumed_at IS NULL AND revoked_at IS NULL"""),
            {"cid": cid},
        )

    def revoke(self, uid: UUID, *, releasing: bool | None = None) -> None:
        self.db.execute(
            text("""UPDATE otp_challenges SET revoked_at=now() WHERE reset_user_id=:uid
            AND (cast(:releasing AS boolean) IS NULL OR (release_binding IS NOT NULL)=:releasing)
            AND consumed_at IS NULL AND revoked_at IS NULL"""),
            {"uid": uid, "releasing": releasing},
        )

    def add(self, cid: UUID, sig: bytes, uid: UUID, binding: bytes | None) -> None:
        self.db.execute(
            text("""INSERT INTO otp_challenges(id,code_digest,expires_at,reset_user_id,release_binding)
            VALUES(:cid,:sig,now()+interval '10 minutes',:uid,:binding)"""),
            dict(cid=cid, sig=sig, uid=uid, binding=binding),
        )

    def replace_signup(self, cid: UUID, sig: bytes, binding: bytes) -> None:
        self.db.execute(
            text("""UPDATE otp_challenges SET revoked_at=now()
            WHERE signup_binding=:binding AND consumed_at IS NULL AND revoked_at IS NULL"""),
            {"binding": binding},
        )
        self.db.execute(
            text("""INSERT INTO otp_challenges(id,code_digest,expires_at,signup_binding)
            VALUES(:cid,:sig,now()+interval '10 minutes',:binding)"""),
            dict(cid=cid, sig=sig, binding=binding),
        )

    def account_id(self, cid: UUID) -> UUID | None:
        uid = self.db.scalar(
            text("SELECT reset_user_id FROM otp_challenges WHERE id=:id"),
            {"id": cid},
        )
        return optional_scalar(UUID, uid)

    def pending(self, cid: UUID, uid: UUID) -> tuple[bytes, bytes | None] | None:
        row = (
            self.db.execute(
                text("""SELECT code_digest,release_binding FROM otp_challenges WHERE id=:id AND reset_user_id=:uid
            AND revoked_at IS NULL AND consumed_at IS NULL AND attempts<5 AND expires_at>clock_timestamp() FOR UPDATE"""),
                {"id": cid, "uid": uid},
            )
            .mappings()
            .first()
        )
        pending = project_optional(_PendingChallenge, row)
        return (pending["code_digest"], pending["release_binding"]) if pending else None

    def pending_signup(self, cid: UUID, binding: bytes) -> bytes | None:
        digest = self.db.scalar(
            text("""SELECT code_digest FROM otp_challenges
            WHERE id=:id AND signup_binding=:binding AND revoked_at IS NULL AND consumed_at IS NULL
              AND attempts<5 AND expires_at>clock_timestamp() FOR UPDATE"""),
            {"id": cid, "binding": binding},
        )
        return optional_scalar(bytes, digest)

    def increment_attempts(self, cid: UUID) -> None:
        self.db.execute(
            text("UPDATE otp_challenges SET attempts=attempts+1 WHERE id=:id"),
            {"id": cid},
        )

    def mark_used(self, cid: UUID) -> None:
        self.db.execute(
            text("UPDATE otp_challenges SET consumed_at=now() WHERE id=:id"),
            {"id": cid},
        )
