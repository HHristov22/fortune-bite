"""Account persistence and locking order for identity changes."""

from dataclasses import asdict
from typing import NoReturn, TypedDict, Unpack
from uuid import UUID

from psycopg.errors import UniqueViolation
from sqlalchemy import ColumnElement, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from data.models.accounts import Account
from data.projections import project_many, project_optional, scalar
from data.repositories.ownership import pass_ownership
from domain.identity import EmailTaken, Membership, ProfileView, SignupDetails


class _MembershipRow(TypedDict):
    id: UUID
    owner: bool
    archived: bool


class _AccountChanges(TypedDict, total=False):
    email: str | None
    gender: str
    email_verified: bool
    recovery_key_digest: bytes | None
    password_hash: str


def _account_conflict(exc: IntegrityError) -> NoReturn:
    if (
        isinstance(exc.orig, UniqueViolation)
        and exc.orig.diag.constraint_name == "users_email_key"
    ):
        raise EmailTaken from exc
    raise exc


class AccountRepository:
    def __init__(self, db: Session):
        self.db = db

    def _active(self, *criteria: ColumnElement[bool]) -> Account | None:
        return self.db.scalar(
            select(Account)
            .where(*criteria, Account.disabled_at.is_(None))
            .with_for_update()
        )

    def by_id(self, uid: UUID) -> Account | None:
        return self._active(Account.id == uid)

    def by_email(self, address: str, *, unverified: bool = False) -> Account | None:
        if unverified:
            return self._active(
                Account.email == address, Account.email_verified.is_(False)
            )
        return self._active(Account.email == address)

    def by_username(self, username: str) -> Account | None:
        return self._active(Account.username == username)

    def username_for_email(self, email: str) -> str | None:
        return self.db.scalar(select(Account.username).where(Account.email == email))

    def insert(
        self, details: SignupDetails, password_hash: str, username: str
    ) -> UUID | None:
        try:
            return self.db.scalar(
                insert(Account)
                .values(
                    username=username,
                    **asdict(details),
                    email_verified=True,
                    password_hash=password_hash,
                )
                .on_conflict_do_nothing(index_elements=["username"])
                .returning(Account.id)
            )
        except IntegrityError as exc:
            _account_conflict(exc)

    def _update(self, uid: UUID, **changes: Unpack[_AccountChanges]) -> Account:
        """The caller holds the row lock. Return the persisted values even with an identity map."""
        return self.db.scalars(
            update(Account)
            .where(Account.id == uid, Account.disabled_at.is_(None))
            .values(**changes)
            .returning(Account)
            .execution_options(populate_existing=True)
        ).one()

    def save_profile(self, uid: UUID, *, email: str, gender: str) -> Account:
        try:
            return self._update(uid, email=email, gender=gender)
        except IntegrityError as exc:
            _account_conflict(exc)

    def confirm_email(self, uid: UUID) -> Account:
        return self._update(uid, email_verified=True, recovery_key_digest=None)

    def release_email(self, uid: UUID) -> None:
        self._update(uid, email=None)

    def set_recovery_key(self, uid: UUID, key_digest: bytes) -> None:
        self._update(uid, recovery_key_digest=key_digest)

    def reset_password(
        self, uid: UUID, password_hash: str, *, email_verified: bool
    ) -> None:
        self._update(
            uid,
            password_hash=password_hash,
            recovery_key_digest=None,
            email_verified=email_verified,
        )

    def avatar(self, uid: UUID, avatar: int) -> ProfileView | None:
        return project_optional(
            ProfileView,
            self.db.execute(
                text("""UPDATE users SET avatar_id=:avatar WHERE id=:u AND disabled_at IS NULL
                RETURNING id,username,first_name,middle_name,last_name,email,avatar_id,gender,email_verified,
                recovery_key_digest IS NOT NULL AS has_recovery_key"""),
                {"avatar": avatar, "u": uid},
            )
            .mappings()
            .one_or_none(),
        )

    def lock_memberships(self, uid: UUID) -> set[UUID]:
        # Lock tables in stable order, then memberships, then the account. A transfer
        # waiting on another departure must see its newly assigned role.
        params = {"u": uid}
        locked = {
            scalar(UUID, table)
            for table in self.db.scalars(
                text("""SELECT g.id FROM memberships m JOIN groups g ON g.id=m.group_id
                WHERE m.user_id=:u AND m.status='active' ORDER BY g.id FOR NO KEY UPDATE OF g"""),
                params,
            )
        }
        self.db.execute(
            text("""SELECT group_id FROM memberships
            WHERE user_id=:u AND status='active' ORDER BY group_id FOR UPDATE"""),
            params,
        ).all()
        return locked

    def active_memberships(self, uid: UUID) -> list[Membership]:
        active = self.db.execute(
            text("""SELECT g.id, m.role='owner' AS owner, g.archived_at IS NOT NULL AS archived
            FROM memberships m JOIN groups g ON g.id=m.group_id
            WHERE m.user_id=:u AND m.status='active' ORDER BY g.id"""),
            {"u": uid},
        )
        return [
            Membership(**row)
            for row in project_many(_MembershipRow, active.mappings().all())
        ]

    def transfer(self, table: UUID, uid: UUID, *, archived: bool) -> None:
        pass_ownership(self.db, table, uid, archived=archived)

    def anonymize(self, uid: UUID) -> None:
        params = {"u": uid}
        self.db.execute(text("DELETE FROM fortune_proposals WHERE user_id=:u"), params)
        self.db.execute(
            text("DELETE FROM otp_challenges WHERE reset_user_id=:u"), params
        )
        self.db.execute(text("DELETE FROM sessions WHERE user_id=:u"), params)
        self.db.execute(
            text("DELETE FROM personal_invites WHERE user_id=:u OR invited_by=:u"),
            params,
        )
        self.db.execute(
            text(
                "UPDATE invites SET revoked_at=now() WHERE created_by=:u AND revoked_at IS NULL"
            ),
            params,
        )
        self.db.execute(
            text("""
            UPDATE memberships SET status='removed',role='member',updated_at=now()
            WHERE user_id=:u AND status='active'
        """),
            params,
        )
        # Preserve foreign keys held by historical draws without retaining credentials.
        self.db.execute(
            text("""
            UPDATE users SET disabled_at=clock_timestamp(),
              username='deleted-'||id::text,email=NULL,email_verified=false,gender=NULL,recovery_key_digest=NULL,
              first_name='Изтрит',middle_name='—',last_name='профил',avatar_id=1,password_hash=NULL
            WHERE id=:u
        """),
            params,
        )
