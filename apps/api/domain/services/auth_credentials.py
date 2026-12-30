"""Password login and recovery with a shared attempt budget per account."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from domain.errors import ErrorKind, fail
from domain.identity import SessionGrant
from domain.interfaces.auth import (
    Account,
    CredentialStore,
    Limit,
    Passwords,
    UsernameLookup,
)
from domain.security import digest
from domain.services.auth_codes import CodeService
from domain.services.auth_sessions import SessionService


@dataclass(frozen=True)
class CredentialService:
    accounts: CredentialStore
    passwords: Passwords
    codes: CodeService
    sessions: SessionService
    limit: Limit
    usernames: UsernameLookup
    normalize_email: Callable[[str], str]

    def _lookup(
        self, identifier: str, purpose: Literal["password", "recover"], ip: str
    ) -> Account | None:
        value = identifier.strip().lower()
        self.limit(purpose + "-ip:" + ip, 60, 600)
        if purpose == "password" and "@" in value and not value.startswith("@"):
            # Password login via email or handle must share one attempt budget.
            try:
                email = self.normalize_email(value)
            except ValueError:
                self.limit(purpose + "-id:" + value, 10, 600)
                return None
            username = self.usernames.username_for_email(email)
            self.limit(purpose + "-id:" + (username or email), 10, 600)
            return self.accounts.by_email(email)
        username = value.removeprefix("@")
        self.limit(purpose + "-id:" + username, 10, 600)
        if not username.isascii() or not username.isalnum():
            return None
        return self.accounts.by_username(username)

    def login(
        self, identifier: str, password: str, ip: str, previous: UUID | None
    ) -> SessionGrant:
        account = self._lookup(identifier, "password", ip)
        if (
            not self.passwords.verify(
                account.password_hash if account else None, password
            )
            or not account
        ):
            fail(
                ErrorKind.UNAUTHENTICATED,
                "credentials",
                "Грешно потребителско име, имейл или парола.",
            )
        return self.sessions.issue(account.id, account.username, previous)

    def check_owner(self, uid: UUID, password: str) -> Account:
        self.limit(f"profile-password:{uid}", 10, 600)
        return self.verify_owner(uid, password)

    def verify_owner(self, uid: UUID, password: str) -> Account:
        """Call only after charging the profile or account closure attempt."""
        account = self.accounts.by_id(uid)
        if not account or not self.passwords.verify(account.password_hash, password):
            fail(ErrorKind.FORBIDDEN, "credentials", "Паролата е грешна.")
        return account

    def recover(
        self,
        identifier: str,
        recovery_key: str,
        password: str,
        ip: str,
        previous: UUID | None,
    ) -> SessionGrant:
        account = self._lookup(identifier, "recover", ip)
        expected = (
            account.recovery_key_digest
            if account and not account.email_verified
            else None
        )
        provided = digest(recovery_key.strip())
        if (
            not secrets.compare_digest(expected or bytes(32), provided)
            or not expected
            or not account
        ):
            fail(
                ErrorKind.INVALID_INPUT,
                "invalid_recovery",
                "Провери потребителското име и ключа за възстановяване.",
            )
        return self._reset(account, password, previous, email_verified=False)

    def reset(
        self, cid: UUID, code: str, password: str, ip: str, previous: UUID | None
    ) -> SessionGrant:
        self.limit("verify:" + ip, 120, 600)
        account = self.codes.consume(cid, code)
        # Only a consumed reset challenge proves mailbox access.
        return self._reset(account, password, previous, email_verified=True)

    def _reset(
        self,
        account: Account,
        password: str,
        previous: UUID | None,
        *,
        email_verified: bool,
    ) -> SessionGrant:
        self.accounts.reset_password(
            account.id, self.passwords.hash(password), email_verified=email_verified
        )
        self.codes.revoke(account.id)
        return self.sessions.replace_all(account.id, account.username, previous)
