"""One-time codes, purpose binding and account recovery by email."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, NoReturn
from uuid import UUID, uuid4

from domain.errors import ErrorKind, fail
from domain.identity import CodeMail, IssuedCode, SignupDetails
from domain.interfaces.auth import (
    Account,
    ChallengeAccounts,
    ChallengeStore,
    Limit,
    Signatures,
)
from domain.interfaces.transactions import UnitOfWork
from domain.security import digest

type AccountPurpose = Literal["reset", "confirm", "release"]


def invalid_code() -> NoReturn:
    fail(
        ErrorKind.INVALID_INPUT,
        "invalid_code",
        "Кодът е грешен или вече не важи. Провери го или поискай нов.",
    )


def new_code() -> str:
    return f"{secrets.randbelow(1000000):06d}"


@dataclass(frozen=True)
class CodeDelivery:
    """Deliver a committed challenge without keeping its request session alive."""

    send: Callable[[CodeMail], bool]
    revoke: Callable[[UUID], None]

    def deliver(self, mail: CodeMail) -> bool:
        delivered = False
        try:
            delivered = self.send(mail)
            return delivered
        finally:
            if not delivered:
                self.revoke(mail.challenge_id)


@dataclass(frozen=True)
class CodeService:
    store: ChallengeStore
    accounts: ChallengeAccounts
    signatures: Signatures
    limit: Limit
    configured: Callable[[], bool]
    work: UnitOfWork
    delivery: CodeDelivery

    def require_mail(
        self, message: str = "В момента не можем да изпратим код."
    ) -> None:
        if not self.configured():
            fail(ErrorKind.UNAVAILABLE, "mail_unavailable", message)

    def start_reset(self, email: str, ip: str) -> IssuedCode:
        self.require_mail("В момента не можем да изпратим код за смяна на паролата.")
        self.limit("start:" + ip, 60, 600)
        self.limit("reset-hour:" + email, 10, 3600)
        self.limit("reset:" + email, 1, 60)
        account = self.accounts.by_email(email)
        if not account:
            return IssuedCode(uuid4())
        return self.issue(account, "reset")

    def start_release(self, email: str, ip: str, nonce: str) -> IssuedCode:
        self.require_mail()
        self.limit("release-ip:" + ip, 15, 600)
        self.limit("release:" + email, 1, 60)
        self.limit("release-hour:" + email, 5, 3600)
        account = self.accounts.by_email(email, unverified=True)
        if not account:
            return IssuedCode(uuid4())
        return self.issue(account, "release", digest(nonce + ":" + email))

    def issue(
        self, account: Account, purpose: AccountPurpose, binding: bytes | None = None
    ) -> IssuedCode:
        if not account.email:
            invalid_code()
        cid, code = uuid4(), new_code()
        sig = self.signatures.sign(cid, code, purpose)
        # Releasing an address must never invalidate its owner's confirmation or reset code.
        self.store.revoke(account.id, releasing=binding is not None)
        self.store.add(cid, sig, account.id, binding)
        # A mistyped, unconfirmed address may belong to somebody else.
        recipient = (
            (account.first_name, account.avatar_id)
            if account.email_verified or purpose == "confirm"
            else None
        )
        mail = CodeMail(cid, account.email, code, purpose, recipient)
        self.work.commit()
        return IssuedCode(cid, mail)

    def issue_signup(self, details: SignupDetails) -> UUID:
        cid, code = uuid4(), new_code()
        self.store.replace_signup(
            cid,
            self.signatures.sign(cid, code, "register"),
            self.signatures.signup_binding(details.email),
        )
        self.work.commit()
        # Registration has a mandatory code step and can report delivery failure directly.
        if not self.delivery.deliver(
            CodeMail(
                cid,
                details.email,
                code,
                "register",
                (details.first_name, details.avatar_id),
            )
        ):
            fail(
                ErrorKind.UNAVAILABLE,
                "mail_unavailable",
                "Не успяхме да изпратим кода. Опитай отново след минута.",
            )
        return cid

    def _verify(self, cid: UUID, code: str, purpose: str, stored: bytes) -> None:
        if not secrets.compare_digest(stored, self.signatures.sign(cid, code, purpose)):
            self.store.increment_attempts(cid)
            # Failed attempts count even when the request rolls back.
            self.work.commit()
            invalid_code()
        # Success commits only together with the requested account change.
        self.store.mark_used(cid)

    def consume_signup(self, cid: UUID, code: str, email: str) -> None:
        stored = self.store.pending_signup(cid, self.signatures.signup_binding(email))
        if stored is None:
            invalid_code()
        self._verify(cid, code, "register", stored)

    def consume(
        self,
        cid: UUID,
        code: str,
        *,
        confirm_for: UUID | None = None,
        binding: bytes | None = None,
    ) -> Account:
        self.require_mail("В момента не можем да потвърдим кода.")
        # Always lock the account before the code, just as in issuance and deletion.
        uid = self.store.account_id(cid)
        if not uid or (confirm_for is not None and uid != confirm_for):
            invalid_code()
        account = self.accounts.by_id(uid)
        if (
            not account
            or not account.email
            or (
                account.email_verified
                and (confirm_for is not None or binding is not None)
            )
        ):
            invalid_code()
        row = self.store.pending(cid, uid)
        if not row or not secrets.compare_digest(row[1] or b"", binding or b""):
            invalid_code()
        purpose = (
            "release" if binding else "confirm" if confirm_for is not None else "reset"
        )
        self._verify(cid, code, purpose, row[0])
        return account

    def release(
        self, cid: UUID, code: str, email: str, nonce: str | None, ip: str
    ) -> None:
        self.limit("release-verify:" + ip, 60, 600)
        if not nonce:
            invalid_code()
        account = self.consume(cid, code, binding=digest(nonce + ":" + email))
        if account.email != email:
            invalid_code()
        # Detach the address without authenticating the caller.
        self.store.revoke(account.id)
        self.accounts.release_email(account.id)

    def revoke(self, uid: UUID) -> None:
        self.store.revoke(uid)
