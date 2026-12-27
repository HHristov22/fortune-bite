from datetime import datetime
from uuid import UUID

from sqlalchemy import TIMESTAMP, ForeignKey, SmallInteger, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "users"
    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    email: Mapped[str | None] = mapped_column(unique=True)
    gender: Mapped[str | None]
    email_verified: Mapped[bool] = mapped_column(server_default=text("false"))
    recovery_key_digest: Mapped[bytes | None]
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None]
    avatar_id: Mapped[int] = mapped_column(SmallInteger)
    first_name: Mapped[str]
    middle_name: Mapped[str]
    last_name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=text("now()")
    )
    disabled_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))

    @property
    def has_recovery_key(self) -> bool:
        return self.recovery_key_digest is not None


class LoginSession(Base):
    __tablename__ = "sessions"
    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    token_digest: Mapped[bytes] = mapped_column(unique=True)
    csrf_digest: Mapped[bytes]
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=text("now()")
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=text("now()")
    )
