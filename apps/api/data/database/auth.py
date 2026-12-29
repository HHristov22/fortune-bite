"""Short-lived transactions outside the request's account changes."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from data.repositories.accounts import AccountRepository
from data.repositories.auth_codes import ChallengeRepository


@dataclass(frozen=True)
class AuthTransactions:
    engine: Engine

    def username_for_email(self, email: str) -> str | None:
        # Release the read connection before charging the independent attempt counter.
        with Session(self.engine) as db:
            return AccountRepository(db).username_for_email(email)

    def revoke_undelivered(self, cid: UUID) -> None:
        # The request may already have returned and closed its own session.
        with Session(self.engine) as db, db.begin():
            ChallengeRepository(db).revoke_undelivered(cid)
