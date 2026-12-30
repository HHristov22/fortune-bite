from collections.abc import Callable, Collection
from datetime import datetime
from uuid import UUID

from domain.entities.event_views import EventView
from domain.entities.events import Action, EventState
from domain.errors import conflict, stale
from domain.interfaces.events import CatalogEvent, EventChange, EventLock
from domain.policies.group_access import missing


def require_unexpired(
    event: EventState | CatalogEvent, now: Callable[[], datetime]
) -> None:
    if event.status == "closed" or (
        event.ends_at is not None and event.ends_at <= now()
    ):
        conflict("Баницата вече е прибрана.")


def locked(
    repo: EventLock,
    e: UUID,
    u: UUID,
    allowed: Collection[str],
    action: Action | None = None,
    *,
    owner: bool = False,
) -> tuple[EventState, str]:
    event = repo.lock(e)
    if not event:
        missing()
    role = repo.membership(event.group_id, u, host=owner)
    require_unexpired(event, repo.now)
    if action and action.expected_version != event.version:
        stale(event.version)
    if event.status not in allowed:
        conflict("Действието не е разрешено на този етап.")
    return event, role


def changed(
    repo: EventChange, event: EventState, u: UUID, *, status: str | None = None
) -> EventView:
    if not repo.advance(event, status):
        conflict("Баницата вече е прибрана.")
    return repo.summary(event.id, u)
