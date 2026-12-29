"""One allocation per request, including retries after the last piece was taken."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from secrets import choice
from typing import NoReturn
from uuid import UUID

from domain.errors import ErrorKind, fail
from domain.interfaces.draws import DrawEvent, DrawRepository, Row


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


class DrawService:
    def __init__(
        self,
        repo: DrawRepository,
        choose: Callable[[Sequence[UUID]], UUID] = choice,
    ):
        self.repo = repo
        self.choose = choose

    def archive(self, e: UUID, u: UUID):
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
    ):
        return self.repo.history(u, event=event, before=before, draw=draw, limit=limit)

    def _window(self, e: UUID, u: UUID, *, lock: bool):
        event = self.repo.event(e, u, lock=lock)
        if not event:
            unavailable()
        now = self.repo.now()
        window = draw_window(event, now)
        if lock and event.status != window.status:
            self.repo.transition(e, window.status)
        if window.deadline and window.deadline <= now and window.status == "closed":
            # A committed closure revokes audio access even on a refused allocation.
            self.repo.commit()
            fail(
                ErrorKind.NOT_FOUND,
                "expired",
                "Празникът приключи. Виж какво ти се падна в „Моите късмети“.",
            )
        return event, window

    def mine(self, e: UUID, u: UUID):
        event, window = self._window(e, u, lock=False)
        results = self.repo.results(e, u)
        counts = self.repo.stock(e)
        return dict(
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

    def draw(self, e: UUID, u: UUID, request_id: UUID) -> tuple[Row, bool]:
        _, window = self._window(e, u, lock=True)
        existing = self.repo.existing(e, u, request_id)
        if existing:
            self.repo.commit()
            return existing, False
        if self.repo.hidden(e, u, request_id):
            fail(ErrorKind.CONFLICT, "removed", "Този късмет е премахнат от историята.")
        if not window.open_now:
            empty = window.status == "open" and not self.repo.stock(e)["remaining"]
            self.repo.commit()
            if empty:
                fail(
                    ErrorKind.CONFLICT, "no_fortunes", "В момента няма готови парчета."
                )
            fail(
                ErrorKind.CONFLICT, "not_open", "В момента не можеш да си вземеш парче."
            )
        ids = self.repo.available(e)
        if not ids:
            self.repo.commit()
            fail(ErrorKind.CONFLICT, "no_fortunes", "В момента няма готови парчета.")
        if not self.repo.allocate(e, u, request_id, self.choose(ids)):
            fail(ErrorKind.CONFLICT, "not_open", "Баницата вече е прибрана.")
        result = self.repo.existing(e, u, request_id)
        if result is None:
            raise RuntimeError("The allocation must produce a visible result")
        # Release the event lock before other requests can fill the worker pool.
        # The personal history trigger shares this write.
        self.repo.commit()
        return result, True
