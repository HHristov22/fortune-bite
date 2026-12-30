"""Verified sign-up and unique handle allocation."""

from dataclasses import dataclass
from uuid import UUID

from domain.errors import ErrorKind, fail
from domain.identity import EmailTaken, SessionGrant, SignupDetails, email_taken
from domain.interfaces.auth import Limit, Passwords, RegistrationStore, UsernameLookup
from domain.services.auth_codes import CodeService
from domain.services.auth_sessions import SessionService
from domain.username import UsernameUnavailable, reserve_username


@dataclass(frozen=True)
class RegistrationService:
    accounts: RegistrationStore
    passwords: Passwords
    codes: CodeService
    sessions: SessionService
    limit: Limit
    usernames: UsernameLookup

    def start(self, details: SignupDetails, ip: str) -> UUID:
        self.codes.require_mail("В момента не можем да изпратим код за регистрация.")
        self.limit("register-ip:" + ip, 60, 600)
        if self.usernames.username_for_email(details.email) is not None:
            email_taken()
        self.limit("register-hour:" + details.email, 10, 3600)
        self.limit("register:" + details.email, 1, 60)
        return self.codes.issue_signup(details)

    def register(
        self,
        details: SignupDetails,
        cid: UUID,
        code: str,
        password: str,
        ip: str,
        previous: UUID | None,
    ) -> SessionGrant:
        self.codes.require_mail("В момента не можем да потвърдим кода.")
        self.limit("register-verify:" + ip, 120, 600)
        self.codes.consume_signup(cid, code, details.email)
        hashed = self.passwords.hash(password)
        uid: UUID | None = None

        def attempt(username: str) -> bool:
            nonlocal uid
            uid = self.accounts.insert(details, hashed, username)
            return uid is not None

        try:
            username = reserve_username(
                details.first_name, details.middle_name, details.last_name, attempt
            )
        except EmailTaken:
            email_taken()
        except UsernameUnavailable:
            fail(ErrorKind.UNAVAILABLE, "username", "Опитай отново след малко.")
        # Account, code consumption and first session commit together.
        assert uid is not None
        return self.sessions.issue(uid, username, previous)
