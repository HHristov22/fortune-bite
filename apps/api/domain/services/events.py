from typing import Literal
from uuid import UUID

from domain.entities.events import (
    Action,
    Collect,
    Edit,
    Omitted,
    SetWriters,
)
from domain.errors import ErrorKind, conflict, fail, stale
from domain.inputs import validate_spoken
from domain.interfaces.events import (
    EventLifecycle,
    EventReader,
)
from domain.occasion import WriterMode, initial_deadline
from domain.policies.contributions import ADDING
from domain.policies.group_access import missing
from domain.services.event_access import changed, locked


def list_events(
    repo: EventReader,
    g: UUID,
    u: UUID,
    view: Literal["current", "past"] | None = None,
    before: UUID | None = None,
):
    repo.membership(g, u)
    if view != "past" and before is not None:
        fail(ErrorKind.INVALID_INPUT, "invalid_cursor", "Избери миналите празници.")
    return repo.list_events(g, u, view, before)


def readable(repo: EventReader, e, u):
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


def management(repo: EventReader, e: UUID, u: UUID):
    event = readable(repo, e, u)
    counts = repo.member_counts(e, event["group_id"])
    return {
        **event,
        **counts,
        "fortunes": repo.fortunes(e, u, event["is_owner"]),
    }


def set_writers(repo: EventLifecycle, event, u, mode: WriterMode):
    if event.writer_mode == mode:
        return
    repo.membership(event.group_id, u, host=True)
    # Previously proposed texts still require an explicit decision.
    repo.write_mode(event, mode)
    repo.audit(event.group_id, u, "event.writers", event.id)


def change_writers(repo: EventLifecycle, e: UUID, u: UUID, data: SetWriters):
    event, _ = locked(
        repo,
        e,
        u,
        ADDING | {"draft"},
        data,
        owner=True,
    )
    set_writers(repo, event, u, data.writer_mode)
    return changed(repo, event, u)


def edit(repo: EventLifecycle, e: UUID, u: UUID, data: Edit):
    event, _ = locked(repo, e, u, {"draft", "collecting", "open"}, data, owner=True)
    if data.ends_on is not None and (
        event.ends_at is not None or event.status != "draft"
    ):
        conflict(
            "Крайната дата вече е записана и не може да се променя.", "deadline_fixed"
        )
    fields = ("voice_id", "audio_mode")
    values = {k: getattr(event, k) for k in fields}
    for key in fields:
        value = getattr(data, key)
        if value is Omitted.VALUE:
            continue
        if value is None:
            fail(
                ErrorKind.INVALID_INPUT,
                "invalid_value",
                "Попълни задължителните полета.",
            )
        values[key] = value
    audio_changed = any(values[key] != getattr(event, key) for key in fields)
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
        set_writers(repo, event, u, data.writer_mode)
    if audio_changed or data.ends_on is not None:
        repo.save_settings(e, values)
    # Saving the deadline is the only activation step for a legacy draft.
    start = event.status == "draft" and data.ends_on is not None
    return changed(repo, event, u, status="collecting" if start else None)


def collect(repo: EventLifecycle, e: UUID, u: UUID, data: Collect):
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


def contributions(repo: EventReader, e: UUID, u: UUID):
    event = readable(repo, e, u)
    return {
        **event,
        "fortunes": repo.by_author(e, u),
    }


def catalog(repo: EventReader, e: UUID, u: UUID):
    event = readable(repo, e, u)
    if event["read_only"]:
        conflict("Баницата вече е прибрана.")
    return repo.catalog(e, u, event["is_owner"])


def validate_event(repo: EventLifecycle, event):
    if not repo.has_fortunes(event.id):
        conflict("Добави поне един късмет.", "incomplete")
    if not event.ends_at or event.ends_at <= repo.now():
        conflict("Избери днешна или бъдеща дата.", "invalid_end")


def prepare(repo: EventLifecycle, e: UUID, u: UUID, data: Action):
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


def text_only(repo: EventLifecycle, e: UUID, u: UUID, data: Action):
    event, _ = locked(repo, e, u, {"preparing", "ready", "open"}, data, owner=True)
    repo.invalidate(e)
    repo.text_only(e)
    return changed(repo, event, u, status="open" if event.status == "open" else "ready")


def publish(repo: EventLifecycle, e: UUID, u: UUID, data: Action):
    event, _ = locked(repo, e, u, {"ready"}, data, owner=True)
    validate_event(repo, event)
    if event.audio_mode == "required":
        # A retired voice can still play a validated, already prepared recording.
        if not repo.ready(e):
            conflict("Изчакай да озвучим всички късмети.", "audio_pending")
    now = repo.now()
    if now >= event.ends_at:
        conflict("Баницата вече е прибрана.")
    repo.start(e, now)
    return changed(repo, event, u, status="open")


def close_event(repo: EventLifecycle, e: UUID, u: UUID, data: Action):
    """Revoke access and queue private objects atomically via the close_audio trigger."""
    event, _ = locked(repo, e, u, {"scheduled", "open"}, data, owner=True)
    when = min(event.ends_at, repo.now())
    repo.close(e, when)
    repo.audit(event.group_id, u, "event.close", event.id)
    return changed(repo, event, u)


def discard_draft(repo: EventLifecycle, e: UUID, u: UUID, version: int):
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
