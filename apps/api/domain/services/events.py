from collections.abc import Sequence
from datetime import datetime
from typing import Literal
from uuid import UUID

from domain.entities.event_views import (
    CatalogChoice,
    ContributionsView,
    EventDetailsView,
    EventListing,
    EventView,
    ManagementView,
    SettingsUpdate,
)
from domain.entities.events import (
    Action,
    Collect,
    Edit,
    EventState,
    Omitted,
    SetWriters,
)
from domain.errors import ErrorKind, conflict, fail, stale
from domain.inputs import validate_spoken
from domain.interfaces.events import (
    CatalogReader,
    ContributionsReader,
    DraftDiscard,
    EventClosure,
    EventCollection,
    EventDetails,
    EventList,
    EventPreparation,
    EventPublication,
    EventValidation,
    ManagementReader,
    SettingsEditor,
    TextOnlySwitch,
    WriterChange,
    WriterPolicy,
)
from domain.occasion import WriterMode, initial_deadline
from domain.policies.contributions import ADDING
from domain.policies.group_access import missing
from domain.services.event_access import changed, locked, require_unexpired


def list_events(
    repo: EventList,
    g: UUID,
    u: UUID,
    view: Literal["current", "past"] | None = None,
    before: UUID | None = None,
) -> EventListing:
    repo.membership(g, u)
    if view != "past" and before is not None:
        fail(ErrorKind.INVALID_INPUT, "invalid_cursor", "Избери миналите празници.")
    return repo.list_events(g, u, view, before)


def _details(repo: EventDetails, e: UUID, u: UUID) -> EventDetailsView:
    found = repo.readable(e)
    if not found:
        missing()
    role = repo.membership(found["group_id"], u)
    event = repo.summary(e, u)
    return {
        **event,
        "can_manage": event["is_owner"] and not event["read_only"],
        "has_legacy": found["has_legacy"],
        "proposals": repo.proposals(e, u, role == "owner")
        if not event["read_only"] or (event["is_owner"] and event["status"] != "closed")
        else [],
    }


def management(repo: ManagementReader, e: UUID, u: UUID) -> ManagementView:
    event = _details(repo, e, u)
    counts = repo.member_counts(e, event["group_id"])
    return {
        **event,
        **counts,
        "fortunes": repo.fortunes(e, u, event["is_owner"]),
    }


def _set_writers(
    repo: WriterChange, event: EventState, u: UUID, mode: WriterMode
) -> None:
    if event.writer_mode == mode:
        return
    # Both commands hold the owner membership lock. Old proposals still need a decision.
    repo.write_mode(event, mode)
    repo.audit(event.group_id, u, "event.writers", event.id)


def change_writers(repo: WriterPolicy, e: UUID, u: UUID, data: SetWriters) -> EventView:
    event, _ = locked(
        repo,
        e,
        u,
        ADDING | {"draft"},
        data,
        owner=True,
    )
    _set_writers(repo, event, u, data.writer_mode)
    return changed(repo, event, u)


def edit(repo: SettingsEditor, e: UUID, u: UUID, data: Edit) -> EventView:
    event, _ = locked(repo, e, u, {"draft", "collecting", "open"}, data, owner=True)
    if data.ends_on is not None and (
        event.ends_at is not None or event.status != "draft"
    ):
        conflict(
            "Крайната дата вече е записана и не може да се променя.", "deadline_fixed"
        )
    if data.voice_id is None or data.audio_mode is None:
        fail(
            ErrorKind.INVALID_INPUT,
            "invalid_value",
            "Попълни задължителните полета.",
        )
    values: SettingsUpdate = {
        "voice_id": event.voice_id if data.voice_id is Omitted.VALUE else data.voice_id,
        "audio_mode": event.audio_mode
        if data.audio_mode is Omitted.VALUE
        else data.audio_mode,
    }
    audio_changed = (
        values["voice_id"] != event.voice_id or values["audio_mode"] != event.audio_mode
    )
    if audio_changed and repo.has_fortunes(event.id):
        conflict("След първия късмет не можеш да променяш озвучаването.")
    if data.ends_on is not None:
        values["ends_at"] = initial_deadline(data.ends_on, repo.now())
    if values["audio_mode"] == "required":
        if event.audio_mode == "text_only" and repo.has_private_text(e):
            conflict(
                "Тези късмети са добавени без звук. За късмети с озвучаване сложи нова трапеза.",
                "private_text",
            )
    if audio_changed:
        repo.check_voice(values["voice_id"], values["audio_mode"])
    if data.writer_mode is not None:
        _set_writers(repo, event, u, data.writer_mode)
    if audio_changed or data.ends_on is not None:
        repo.save_settings(e, values)
    # Saving the deadline is the only activation step for a legacy draft.
    start = event.status == "draft" and data.ends_on is not None
    return changed(repo, event, u, status="collecting" if start else None)


def collect(repo: EventCollection, e: UUID, u: UUID, data: Collect) -> EventView:
    event, _ = locked(
        repo, e, u, {"draft", "collecting", "preparing", "ready"}, data, owner=True
    )
    if not event.ends_at and not data.draft:
        conflict("Избери кога ще вдигнем трапезата.", "invalid_end")
    if event.status == "collecting" and not data.draft:
        # Older clients still send /collect after saving settings.
        return repo.summary(e, u)
    if event.status != "draft" and not data.confirm:
        conflict("Потвърди връщането към редакция.", "confirm_required")
    if event.status in {"preparing", "ready"} and event.audio_mode == "required":
        repo.invalidate(e)
    return changed(repo, event, u, status="draft" if data.draft else "collecting")


def contributions(repo: ContributionsReader, e: UUID, u: UUID) -> ContributionsView:
    event = _details(repo, e, u)
    return {
        **event,
        "fortunes": repo.by_author(e, u),
    }


def catalog(repo: CatalogReader, e: UUID, u: UUID) -> Sequence[CatalogChoice]:
    event = repo.catalog_event(e)
    if event is None:
        missing()
    role = repo.membership(event.group_id, u)
    require_unexpired(event, repo.now)
    return repo.catalog(e, u, role == "owner")


def validate_event(repo: EventValidation, event: EventState) -> datetime:
    if not repo.has_fortunes(event.id):
        conflict("Добави поне един късмет.", "incomplete")
    if not event.ends_at or event.ends_at <= repo.now():
        conflict("Избери днешна или бъдеща дата.", "invalid_end")
    return event.ends_at


def prepare(repo: EventPreparation, e: UUID, u: UUID, data: Action) -> EventView:
    event, _ = locked(repo, e, u, {"collecting"}, data, owner=True)
    validate_event(repo, event)
    if event.audio_mode == "required":
        repo.check_voice(event.voice_id, event.audio_mode)
        for spoken in repo.spoken(event):
            validate_spoken(spoken)
    repo.sync_size(event)
    status = "ready"
    if event.audio_mode == "required":
        repo.prepare(e)
        if not repo.enqueue(e):
            status = "preparing"

    return changed(repo, event, u, status=status)


def text_only(repo: TextOnlySwitch, e: UUID, u: UUID, data: Action) -> EventView:
    event, _ = locked(repo, e, u, {"preparing", "ready", "open"}, data, owner=True)
    repo.invalidate(e)
    repo.text_only(e)
    return changed(repo, event, u, status="open" if event.status == "open" else "ready")


def publish(repo: EventPublication, e: UUID, u: UUID, data: Action) -> EventView:
    event, _ = locked(repo, e, u, {"ready"}, data, owner=True)
    deadline = validate_event(repo, event)
    if event.audio_mode == "required":
        # A retired voice can still play a validated, already prepared recording.
        if not repo.ready(e):
            conflict("Изчакай да озвучим всички късмети.", "audio_pending")
    now = repo.now()
    if now >= deadline:
        conflict("Баницата вече е прибрана.")
    repo.start(e, now)
    return changed(repo, event, u, status="open")


def close_event(repo: EventClosure, e: UUID, u: UUID, data: Action) -> EventView:
    """Revoke access and queue private objects atomically via the close_audio trigger."""
    event, _ = locked(repo, e, u, {"scheduled", "open"}, data, owner=True)
    # Older open and scheduled occasions may never have received a deadline.
    now = repo.now()
    when = min(event.ends_at, now) if event.ends_at is not None else now
    repo.close(e, when)
    repo.audit(event.group_id, u, "event.close", event.id)
    return changed(repo, event, u)


def discard_draft(repo: DraftDiscard, e: UUID, u: UUID, version: int) -> None:
    event = repo.lock(e)
    if not event:
        missing()
    repo.membership(event.group_id, u, host=True)
    if event.version != version:
        stale(event.version)
    expired = event.ends_at and event.ends_at <= repo.now()
    undated = event.status == "draft" and event.ends_at is None
    if event.status not in {"draft", "collecting", "preparing", "ready"} or not (
        expired or undated
    ):
        conflict("Можеш да изтриеш само изтекла чернова или чернова без дата.")
    repo.audit(event.group_id, u, "draft.discard", e)
    repo.discard(e)
