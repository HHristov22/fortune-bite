"""Account persistence and locking order for identity changes."""

from dataclasses import asdict
from typing import NoReturn

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from data.models.accounts import Account
from data.repositories.ownership import pass_ownership
from domain.identity import EmailTaken, Membership, SignupDetails


def _account_conflict(exc: IntegrityError) -> NoReturn:
    if (
        getattr(exc.orig, "sqlstate", None) == "23505"
        and exc.orig.diag.constraint_name == "users_email_key"
    ):
        raise EmailTaken from exc
    raise exc


class AccountRepository:
    def __init__(self, db: Session):
        self.db = db

    def _active(self, *criteria):
        return self.db.scalar(
            select(Account)
            .where(*criteria, Account.disabled_at.is_(None))
            .with_for_update()
        )

    def by_id(self, uid):
        return self._active(Account.id == uid)

    def by_email(self, address, *, unverified=False):
        if unverified:
            return self._active(
                Account.email == address, Account.email_verified.is_(False)
            )
        return self._active(Account.email == address)

    def by_username(self, username):
        return self._active(Account.username == username)

    def username_for_email(self, email):
        # Release this connection before the independent attempt counter opens one.
        with self.db.begin():
            return self.db.scalar(
                select(Account.username).where(Account.email == email)
            )

    def insert(self, details: SignupDetails, password_hash, username):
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

    def save(self):
        try:
            self.db.flush()
        except IntegrityError as exc:
            _account_conflict(exc)

    def avatar(self, uid, avatar):
        return (
            self.db.execute(
                text("""UPDATE users SET avatar_id=:avatar WHERE id=:u AND disabled_at IS NULL
                RETURNING id,username,first_name,middle_name,last_name,email,avatar_id,gender,email_verified,
                recovery_key_digest IS NOT NULL AS has_recovery_key"""),
                {"avatar": avatar, "u": uid},
            )
            .mappings()
            .one_or_none()
        )

    def lock_memberships(self, uid):
        # Lock tables in stable order, then memberships, then the account. A transfer
        # waiting on another departure must see its newly assigned role.
        params = {"u": uid}
        locked = set(
            self.db.scalars(
                text("""SELECT g.id FROM memberships m JOIN groups g ON g.id=m.group_id
                WHERE m.user_id=:u AND m.status='active' ORDER BY g.id FOR NO KEY UPDATE OF g"""),
                params,
            )
        )
        self.db.execute(
            text("""SELECT group_id FROM memberships
            WHERE user_id=:u AND status='active' ORDER BY group_id FOR UPDATE"""),
            params,
        ).all()
        return locked

    def active_memberships(self, uid):
        active = self.db.execute(
            text("""SELECT g.id,g.archived_at,m.role FROM memberships m JOIN groups g ON g.id=m.group_id
            WHERE m.user_id=:u AND m.status='active' ORDER BY g.id"""),
            {"u": uid},
        )
        return [
            Membership(row.id, row.role == "owner", row.archived_at is not None)
            for row in active
        ]

    def transfer(self, table, uid, *, archived):
        pass_ownership(self.db, table, uid, archived=archived)

    def anonymize(self, uid):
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
