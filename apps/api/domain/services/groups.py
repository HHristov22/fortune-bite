"""Create and maintain a table and its primary occasion in one transaction."""

from uuid import UUID

from domain.entities.groups import TableSettings
from domain.interfaces.groups import (
    GroupReader,
    GroupView,
    GroupWriter,
    InvitationIssuer,
)
from domain.occasion import initial_deadline
from domain.policies.group_access import missing, require_role


def _group(repo: GroupView, g: UUID, actor: UUID):
    group = repo.group(g, actor)
    if group is None:
        missing()
    return group


class GroupQueries:
    def __init__(self, repo: GroupReader):
        self.repo = repo

    def groups(self, actor: UUID):
        return self.repo.groups(actor)

    def archived(self, actor: UUID):
        return self.repo.archived(actor)

    def get(self, g: UUID, actor: UUID):
        return _group(self.repo, g, actor)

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


class GroupService:
    def __init__(self, repo: GroupWriter):
        self.repo = repo

    def create(
        self, actor: UUID, settings: TableSettings, invitations: InvitationIssuer
    ):
        self.repo.limit(f"group:{actor}", 30, 3600)
        invitations.count_attempt(actor)
        self.repo.require_enabled_user(actor)
        self.repo.check_voice(settings.default_voice_id, settings.audio_mode)
        deadline = initial_deadline(settings.ends_on, self.repo.now())
        g = self.repo.create(actor, settings, deadline)
        issued = invitations.issue(g, actor)
        return {**_group(self.repo, g, actor), "code": issued["code"]}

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
        return _group(self.repo, g, actor)
