"""Create and maintain a table and its primary occasion in one transaction."""

from uuid import UUID

from domain.entities.groups import TableSettings
from domain.errors import ErrorKind, fail
from domain.interfaces.groups import GroupRepository
from domain.occasion import end_of_day
from domain.policies.group_access import missing, require_role
from domain.services.invitations import InvitationService
from domain.services.memberships import MembershipService


class GroupService:
    def __init__(self, repo: GroupRepository):
        self.repo = repo
        self.invitations = InvitationService(repo.invitations)
        self.memberships = MembershipService(repo.memberships)

    def groups(self, actor: UUID):
        return self.repo.groups(actor)

    def archived(self, actor: UUID):
        return self.repo.archived(actor)

    def get(self, g: UUID, actor: UUID):
        group = self.repo.group(g, actor)
        if group is None:
            missing()
        return group

    def create(self, actor: UUID, settings: TableSettings):
        self.repo.limit(f"group:{actor}", 30, 3600)
        self.invitations.count_attempt(actor)
        self.repo.require_enabled_user(actor)
        self.repo.check_voice(settings.default_voice_id, settings.audio_mode)
        deadline = end_of_day(settings.ends_on)
        if deadline <= self.repo.now():
            fail(
                ErrorKind.INVALID_INPUT, "invalid_end", "Избери днешна или бъдеща дата."
            )
        g = self.repo.create(actor, settings, deadline)
        issued = self.invitations.issue(g, actor)
        return {**self.get(g, actor), "code": issued["code"]}

    def delete(self, g: UUID, actor: UUID) -> None:
        # Ownership may change while waiting for draws and departures to finish.
        require_role(self.repo.deletion_role(g, actor, lock=False), host=True)
        if not self.repo.lock_for_deletion(g):
            missing()
        require_role(self.repo.deletion_role(g, actor, lock=True), host=True)
        self.repo.delete(g)

    def rename(self, g: UUID, actor: UUID, name: str):
        if not self.repo.active(g, actor):
            missing()
        self.repo.lock_occasion(g)
        self.repo.membership(g, actor, host=True, lock=True)
        self.repo.rename(g, name)
        return self.get(g, actor)

    def counts(self, g: UUID, actor: UUID, event: UUID | None):
        self.repo.membership(g, actor)
        # Resolve one occasion even for clients that omit the selector.
        occasion = self.repo.occasion(g, event)
        if event is not None and occasion is None:
            missing()
        return self.repo.counts(g, occasion)

    def audio_overview(self, g: UUID, actor: UUID):
        self.repo.membership(g, actor, host=True)
        return self.repo.audio_overview(g)
