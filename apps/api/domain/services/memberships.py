"""Membership changes preserve private results and leave one active owner."""

from collections.abc import Sequence
from uuid import UUID

from domain.entities import group_views as views
from domain.interfaces.groups import MembershipReader, MembershipRepository
from domain.policies.group_access import forbidden


class MembershipQueries:
    def __init__(self, repo: MembershipReader):
        self.repo = repo

    def members(self, g: UUID, actor: UUID) -> Sequence[views.Member]:
        self.repo.membership(g, actor)
        return self.repo.members(g)


class MembershipService:
    def __init__(self, repo: MembershipRepository):
        self.repo = repo

    def leave(self, g: UUID, actor: UUID) -> None:
        if self.repo.membership(g, actor, lock=True) == "owner":
            self.repo.pass_ownership(g, actor)
        self.repo.deactivate(g, actor)
        self.repo.audit(g, actor, "member.leave")

    def remove(self, g: UUID, actor: UUID, target: UUID) -> None:
        self.repo.membership(g, actor, host=True, lock=True)
        if self.repo.membership(g, target) == "owner":
            forbidden()
        self.repo.deactivate(g, target)
        self.repo.audit(g, actor, "member.remove")
