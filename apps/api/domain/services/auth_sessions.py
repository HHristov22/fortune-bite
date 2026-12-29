"""Per-device sessions and revocation as part of the caller's transaction."""

import secrets
from dataclasses import dataclass
from uuid import UUID

from domain.errors import ErrorKind, fail
from domain.identity import SessionGrant
from domain.interfaces.auth import SessionStore
from domain.security import digest

IDLE_SECONDS = 7 * 24 * 3600


@dataclass(frozen=True)
class SessionService:
    store: SessionStore

    def issue(self, uid: UUID, username: str, previous: UUID | None) -> SessionGrant:
        if previous is not None:
            self.logout(previous)
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.store.add(uid, digest(token), digest(csrf))
        return SessionGrant(username, token, csrf)

    def activity(self, sid: UUID) -> None:
        if not self.store.touch(sid):
            fail(
                ErrorKind.UNAUTHENTICATED, "expired", "Сесията ти изтече. Влез отново."
            )

    def logout(self, sid: UUID) -> None:
        self.store.revoke(sid)

    def logout_all(self, uid: UUID) -> None:
        self.store.lock_user(uid)
        self.store.revoke_all(uid)

    def replace_all(
        self, uid: UUID, username: str, previous: UUID | None
    ) -> SessionGrant:
        """Rotate sessions after a credential change under the existing account lock."""
        self.store.revoke_all(uid)
        return self.issue(uid, username, previous)
