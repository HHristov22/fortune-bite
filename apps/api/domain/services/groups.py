"""Create and maintain a table and its primary occasion in one transaction."""

from collections.abc import Sequence
from uuid import UUID

from domain.entities import group_views as views
from domain.entities.groups import TableSettings
from domain.interfaces.groups import (
    GroupReader,
    GroupView,
    GroupWriter,
    InvitationIssuer,
)
from domain.occasion import initial_deadline
from domain.policies.group_access import missing, require_role


def _group(repo: GroupView, g: UUID, actor: UUID) -> views.Group:
    group = repo.group(g, actor)
    if group is None:
        missing()
    return group


class GroupQueries:
    def __init__(self, repo: GroupReader):
        self.repo = repo

    def groups(self, actor: UUID) -> Sequence[views.Group]:
        return self.repo.groups(actor)

    def archived(self, actor: UUID) -> Sequence[views.ArchivedGroup]:
        return self.repo.archived(actor)

    def get(self, g: UUID, actor: UUID) -> views.Group:
        return _group(self.repo, g, actor)

    def counts(
        self, g: UUID, actor: UUID, event: UUID | None
    ) -> Sequence[views.DrawCount]:
        self.repo.membership(g, actor)
        # Resolve one occasion even for clients that omit the selector.
        occasion = self.repo.occasion(g, event)
        if event is not None and occasion is None:
            missing()
        return self.repo.counts(g, occasion)

    def audio_overview(self, g: UUID, actor: UUID) -> views.AudioOverview:
        self.repo.membership(g, actor, host=True)
        return self.repo.audio_overview(g)


class GroupService:
    def __init__(self, repo: GroupWriter):
        self.repo = repo

    def create(
        self, actor: UUID, settings: TableSettings, invitations: InvitationIssuer
    ) -> views.CreatedGroup:
        self.repo.limit(f"group:{actor}", 30, 3600)
        invitations.count_attempt(actor)
        self.repo.require_enabled_user(actor)
        self.repo.check_voice(settings.default_voice_id, settings.audio_mode)
        deadline = initial_deadline(settings.ends_on, self.repo.now())
        g = self.repo.create(actor, settings, deadline)
        issued = invitations.issue(g, actor)
        group = _group(self.repo, g, actor)
        primary = group["event_id"]
        if primary is None:
            raise RuntimeError("New table has no primary event")
        return {**group, "event_id": primary, "code": issued["code"]}

    def delete(self, g: UUID, actor: UUID) -> None:
        # Ownership may change while waiting for draws and departures to finish.
        require_role(self.repo.deletion_role(g, actor, lock=False), host=True)
        if not self.repo.lock_for_deletion(g):
            missing()
        require_role(self.repo.deletion_role(g, actor, lock=True), host=True)
        self.repo.delete(g)

    def rename(self, g: UUID, actor: UUID, name: str) -> views.Group:
        if not self.repo.active(g, actor):
            missing()
        self.repo.lock_occasion(g)
        self.repo.membership(g, actor, host=True, lock=True)
        self.repo.rename(g, name)
        return _group(self.repo, g, actor)
