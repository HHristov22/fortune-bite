"""One allocation per request, including retries after the last piece was taken."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from secrets import choice
from typing import NoReturn
from uuid import UUID

from domain.entities.draw_views import (
    ArchiveEntry,
    DrawResult,
    HistoryEntry,
    PersonalDraws,
)
from domain.errors import DomainError, ErrorKind, fail
from domain.interfaces.draws import DrawAccess, DrawEvent, DrawReader, DrawWriter
from domain.interfaces.transactions import UnitOfWork


def unavailable() -> NoReturn:
    fail(ErrorKind.NOT_FOUND, "not_found", "Тази баница не е достъпна.")


@dataclass(frozen=True, slots=True)
class DrawWindow:
    status: str
    deadline: datetime | None
    open_now: bool


def draw_window(event: DrawEvent, now: datetime) -> DrawWindow:
    status = event.status
    deadline = event.purge_after or (
        event.ends_at + timedelta(days=90) if event.ends_at else None
    )
    if status in ("scheduled", "open"):
        if event.ends_at and now >= event.ends_at:
            status = "closed"
        elif status == "scheduled" and event.starts_at and now >= event.starts_at:
            status = "open"
    open_now = (
        status == "open"
        and (not event.starts_at or now >= event.starts_at)
        and bool(event.ends_at and now < event.ends_at)
    )
    return DrawWindow(status, deadline, open_now)


def load_window(
    repo: DrawAccess, e: UUID, u: UUID, *, lock: bool
) -> tuple[DrawEvent, DrawWindow, datetime]:
    event = repo.event(e, u, lock=lock)
    if not event:
        unavailable()
    now = repo.now()
    return event, draw_window(event, now), now


def expired(window: DrawWindow, now: datetime) -> bool:
    return (
        window.status == "closed"
        and window.deadline is not None
        and window.deadline <= now
    )


def history_only() -> NoReturn:
    fail(
        ErrorKind.NOT_FOUND,
        "expired",
        "Празникът приключи. Виж какво ти се падна в „Моите късмети“.",
    )


class DrawQueries:
    def __init__(self, repo: DrawReader):
        self.repo = repo

    def archive(self, e: UUID, u: UUID) -> Sequence[ArchiveEntry]:
        if not self.repo.archive_access(e, u):
            unavailable()
        return self.repo.archive(e)

    def history(
        self,
        u: UUID,
        *,
        event: UUID | None,
        before: UUID | None,
        draw: UUID | None,
        limit: int,
    ) -> Sequence[HistoryEntry]:
        return self.repo.history(u, event=event, before=before, draw=draw, limit=limit)

    def mine(self, e: UUID, u: UUID) -> PersonalDraws:
        event, window, now = load_window(self.repo, e, u, lock=False)
        if expired(window, now):
            history_only()
        results = self.repo.results(e, u)
        counts = self.repo.stock(e)
        return PersonalDraws(
            title=event.title,
            status=window.status,
            timezone=event.timezone,
            starts_at=event.starts_at,
            ends_at=event.ends_at,
            available_until=window.deadline,
            can_draw=window.open_now and counts["remaining"] > 0,
            **counts,
            results=results,
            result=results[0] if results else None,
        )


class DrawService:
    def __init__(
        self,
        repo: DrawWriter,
        work: UnitOfWork,
        choose: Callable[[Sequence[UUID]], UUID] = choice,
    ):
        self.repo = repo
        self.work = work
        self.choose = choose

    def draw(self, e: UUID, u: UUID, request_id: UUID) -> tuple[DrawResult, bool]:
        event, window, now = load_window(self.repo, e, u, lock=True)
        transitioned = event.status != window.status
        if transitioned:
            self.repo.transition(e, window.status)
        try:
            existing, ids = self._selection(e, u, request_id, window, now)
        except DomainError:
            # Even a refused draw must persist a real closure to revoke audio.
            if transitioned:
                self.work.commit()
            raise
        if existing is not None:
            # Even a replay holds FOR UPDATE. Release it before FastAPI queues
            # response validation on a pool potentially full of waiting draws.
            self.work.commit()
            return existing, False
        if not self.repo.allocate(e, u, request_id, self.choose(ids)):
            fail(ErrorKind.CONFLICT, "not_open", "Баницата вече е прибрана.")
        result = self.repo.existing(e, u, request_id)
        if result is None:
            raise RuntimeError("The allocation must produce a visible result")
        # Release the event lock before other requests can fill the worker pool.
        # The personal history trigger shares this write.
        self.work.commit()
        return result, True

    def _selection(
        self, e: UUID, u: UUID, request_id: UUID, window: DrawWindow, now: datetime
    ) -> tuple[DrawResult | None, Sequence[UUID]]:
        if expired(window, now):
            history_only()
        existing = self.repo.existing(e, u, request_id)
        if existing:
            return existing, ()
        if self.repo.hidden(e, u, request_id):
            fail(ErrorKind.CONFLICT, "removed", "Този късмет е премахнат от историята.")
        if not window.open_now:
            empty = window.status == "open" and not self.repo.stock(e)["remaining"]
            if empty:
                fail(
                    ErrorKind.CONFLICT, "no_fortunes", "В момента няма готови парчета."
                )
            fail(
                ErrorKind.CONFLICT, "not_open", "В момента не можеш да си вземеш парче."
            )
        ids = self.repo.available(e)
        if not ids:
            fail(ErrorKind.CONFLICT, "no_fortunes", "В момента няма готови парчета.")
        return None, ids
