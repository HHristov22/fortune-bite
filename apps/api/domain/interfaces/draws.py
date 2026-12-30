"""Access to private results and the locked allocation transaction."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from domain.entities.draw_views import ArchiveEntry, DrawResult, HistoryEntry
from domain.entities.stock import Stock as Stock


@dataclass(frozen=True, slots=True)
class DrawEvent:
    status: str
    timezone: str
    title: str
    starts_at: datetime | None
    ends_at: datetime | None
    purge_after: datetime | None


class DrawAccess(Protocol):
    def event(self, e: UUID, u: UUID, *, lock: bool) -> DrawEvent | None: ...
    def now(self) -> datetime: ...
    def stock(self, e: UUID) -> Stock: ...


class DrawReader(DrawAccess, Protocol):
    def archive_access(self, e: UUID, u: UUID) -> bool: ...
    def archive(self, e: UUID) -> Sequence[ArchiveEntry]: ...
    def history(
        self,
        u: UUID,
        *,
        event: UUID | None,
        before: UUID | None,
        draw: UUID | None,
        limit: int,
    ) -> Sequence[HistoryEntry]: ...
    def results(self, e: UUID, u: UUID) -> Sequence[DrawResult]: ...


class DrawWriter(DrawAccess, Protocol):
    def transition(self, e: UUID, status: str) -> None: ...
    def existing(self, e: UUID, u: UUID, request_id: UUID) -> DrawResult | None: ...
    def hidden(self, e: UUID, u: UUID, request_id: UUID) -> bool: ...
    def available(self, e: UUID) -> Sequence[UUID]: ...
    def allocate(self, e: UUID, u: UUID, request_id: UUID, fortune: UUID) -> bool: ...
