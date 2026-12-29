"""Access to private results and the locked allocation transaction."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, TypedDict
from uuid import UUID

Row = Mapping[str, object]


@dataclass(frozen=True, slots=True)
class DrawEvent:
    status: str
    timezone: str
    title: str
    starts_at: datetime | None
    ends_at: datetime | None
    purge_after: datetime | None


class Stock(TypedDict):
    total: int
    remaining: int
    pending: int
    failed: int


class DrawAccess(Protocol):
    def event(self, e: UUID, u: UUID, *, lock: bool) -> DrawEvent | None: ...
    def now(self) -> datetime: ...
    def stock(self, e: UUID) -> Stock: ...


class DrawReader(DrawAccess, Protocol):
    def archive_access(self, e: UUID, u: UUID) -> bool: ...
    def archive(self, e: UUID) -> Sequence[Row]: ...
    def history(
        self,
        u: UUID,
        *,
        event: UUID | None,
        before: UUID | None,
        draw: UUID | None,
        limit: int,
    ) -> Sequence[Row]: ...
    def results(self, e: UUID, u: UUID) -> Sequence[Row]: ...


class DrawWriter(DrawAccess, Protocol):
    def transition(self, e: UUID, status: str) -> None: ...
    def existing(self, e: UUID, u: UUID, request_id: UUID) -> Row | None: ...
    def hidden(self, e: UUID, u: UUID, request_id: UUID) -> bool: ...
    def available(self, e: UUID) -> Sequence[UUID]: ...
    def allocate(self, e: UUID, u: UUID, request_id: UUID, fortune: UUID) -> bool: ...
