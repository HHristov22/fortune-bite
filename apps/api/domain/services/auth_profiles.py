"""Profile changes, proof of address and account closure."""

import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from domain.errors import ErrorKind, fail
from domain.identity import EmailTaken, IssuedCode, email_taken
from domain.interfaces.auth import Account, Limit, ProfileStore
from domain.security import digest
from domain.services.auth_codes import CodeService
from domain.services.auth_credentials import CredentialService


@dataclass(frozen=True)
class ProfileService:
    profiles: ProfileStore
    credentials: CredentialService
    codes: CodeService
    limit: Limit

    def request_confirmation(
        self, uid: UUID, email: str | None, password: str
    ) -> IssuedCode:
        self.codes.require_mail()
        self.limit(f"confirm:{uid}", 1, 60)
        if email:
            self.limit("email:" + email, 10, 3600)
        account = self.credentials.check_owner(uid, password)
        if account.email_verified or not account.email or account.email != email:
            fail(ErrorKind.CONFLICT, "confirmation", "Провери имейла в профила си.")
        return self.codes.issue(account, "confirm")

    def confirm(self, uid: UUID, cid: UUID, code: str) -> Account:
        self.limit(f"confirm-code:{uid}", 15, 600)
        account = self.codes.consume(cid, code, confirm_for=uid)
        account.recovery_key_digest = None
        self.codes.revoke(account.id)
        account.email_verified = True
        return account

    def edit(self, uid: UUID, password: str, email: str, gender: str) -> Account:
        account = self.credentials.check_owner(uid, password)
        if email != account.email:
            if account.email_verified:
                fail(
                    ErrorKind.CONFLICT, "verified_email", "Този имейл вече е потвърден."
                )
            self.codes.revoke(account.id)
            account.email = email
        account.gender = gender
        try:
            self.profiles.save()
        except EmailTaken:
            email_taken()
        return account

    def recovery_key(self, uid: UUID, password: str) -> str:
        self.limit(f"key-issue:{uid}", 5, 600)
        account = self.credentials.check_owner(uid, password)
        if account.email_verified:
            fail(
                ErrorKind.CONFLICT,
                "verified_email",
                "Можеш да смениш паролата си чрез потвърдения си имейл.",
            )
        key = secrets.token_urlsafe(32)
        account.recovery_key_digest = digest(key)
        return key

    def avatar(self, uid: UUID, avatar: int) -> Mapping:
        row = self.profiles.avatar(uid, avatar)
        if row is None:
            fail(
                ErrorKind.UNAUTHENTICATED, "expired", "Сесията ти изтече. Влез отново."
            )
        return row

    def delete(self, uid: UUID, password: str) -> None:
        self.limit(f"close-account:{uid}", 5, 600)
        locked = self.profiles.lock_memberships(uid)
        self.credentials.verify_owner(uid, password)
        # A new membership may have committed between the first two locks.
        active = self.profiles.active_memberships(uid)
        if any(row.id not in locked for row in active):
            fail(
                ErrorKind.CONFLICT,
                "membership_changed",
                "Трапезите ти се промениха. Опитай отново.",
            )
        for row in active:
            if row.owner:
                self.profiles.transfer(row.id, uid, archived=row.archived)
        self.profiles.anonymize(uid)
