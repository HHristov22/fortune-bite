"""Invitation attempts share the same per-account limit across all tables."""

import secrets
from collections.abc import Sequence
from typing import NoReturn
from uuid import UUID

from domain.entities import group_views as views
from domain.errors import ErrorKind, fail
from domain.interfaces.groups import InvitationReader, InvitationRepository
from domain.policies.group_access import missing
from domain.policies.invitations import INVITATION_ATTEMPTS, INVITATION_WINDOW_SECONDS


def invalid_code() -> NoReturn:
    fail(
        ErrorKind.CONFLICT,
        "invalid_code",
        "Провери кода или поискай нов от някого на трапезата.",
    )


def invite_unavailable() -> NoReturn:
    fail(
        ErrorKind.CONFLICT,
        "invite_unavailable",
        "Не успяхме да изпратим поканата. Провери потребителското име и списъка с изпратени покани.",
    )


class InvitationQueries:
    def __init__(self, repo: InvitationReader):
        self.repo = repo

    def codes(self, g: UUID, actor: UUID) -> Sequence[views.ActiveCode]:
        self.repo.membership(g, actor, host=True)
        return self.repo.codes(g)

    def incoming(self, actor: UUID) -> Sequence[views.IncomingInvitation]:
        return self.repo.incoming(actor)

    def outgoing(self, g: UUID, actor: UUID) -> Sequence[views.OutgoingInvitation]:
        self.repo.membership(g, actor)
        return self.repo.outgoing(g, actor)


class InvitationService:
    def __init__(self, repo: InvitationRepository):
        self.repo = repo

    def count_attempt(self, actor: UUID) -> None:
        self.repo.limit(
            f"invite:{actor}", INVITATION_ATTEMPTS, INVITATION_WINDOW_SECONDS
        )

    def issue(self, g: UUID, actor: UUID) -> views.IssuedCode:
        """For a newly created or locked table, after charging the shared limit."""
        code = "".join(
            secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10)
        )
        code_id = self.repo.issue(g, actor, code)
        self.repo.audit(g, actor, "code.issue")
        return {"id": code_id, "code": code}

    def create_code(self, g: UUID, actor: UUID) -> views.IssuedCode:
        self.count_attempt(actor)
        self.repo.membership(g, actor, lock=True)
        return self.issue(g, actor)

    def revoke_code(self, g: UUID, i: UUID, actor: UUID) -> None:
        self.repo.membership(g, actor, host=True, lock=True)
        if not self.repo.revoke_code(g, i):
            missing()
        self.repo.audit(g, actor, "code.revoke")

    def join(self, actor: UUID, code: str) -> UUID:
        self.repo.limit(f"join:{actor}", 30, 600)
        # Legacy codes can be case-sensitive.
        normalized = code.upper() if len(code) == 10 else code
        g = self.repo.code_group(normalized)
        if g is None:
            invalid_code()
        self.repo.lock_group(g)
        active = self.repo.active_code(g, actor, normalized)
        if active is None:
            invalid_code()
        if self.repo.activate(g, actor):
            # An existing active membership never spends another use.
            if active.exhausted:
                invalid_code()
            self.repo.increment_uses(active.id)
            self.repo.audit(g, actor, "code.join")
        self.repo.revoke_pending(g, actor)
        return g

    def invite(self, g: UUID, actor: UUID, username: str) -> views.OutgoingInvitation:
        name = username.removeprefix("@").lower()
        self.count_attempt(actor)
        self.repo.limit(f"recipient:{actor}:{name}", 6, 600)
        self.repo.membership(g, actor, lock=True)
        target = self.repo.recipient(g, actor, name)
        if target is None:
            invite_unavailable()
        invitation = self.repo.send(g, actor, target.id)
        if invitation is None:
            invite_unavailable()
        self.repo.audit(g, actor, "invitation.send")
        return {**invitation, "username": target.username}

    def revoke(self, g: UUID, i: UUID, actor: UUID) -> None:
        self.repo.membership(g, actor, lock=True)
        if not self.repo.revoke_invitation(g, i, actor):
            missing()
        self.repo.audit(g, actor, "invitation.revoke")

    def respond(self, i: UUID, actor: UUID, *, accept: bool) -> UUID:
        g = self.repo.invitation_group(i, actor)
        if g is None:
            missing()
        self.repo.lock_group(g)
        sender = self.repo.sender(i, g, actor)
        if sender is None:
            fail(ErrorKind.CONFLICT, "invite_closed", "Тази покана вече не важи.")
        if accept:
            self.repo.membership(g, sender)
            self.repo.activate(g, actor)
        self.repo.set_status(i, "accepted" if accept else "declined")
        if accept:
            self.repo.audit(g, actor, "invitation.accepted")
        return g
