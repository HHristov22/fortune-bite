"""Private drawing results and public archive entries have different audiences."""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal, TypedDict
from uuid import UUID

from domain.entities.stock import Stock


class FortuneText(TypedDict):
    display_text: str
    source: Literal["builtin", "manual"]
    author_name: str | None


class ArchiveEntry(FortuneText):
    recipient_name: str | None
    audio_url: None


class Receipt(FortuneText):
    draw_id: UUID
    event_id: UUID
    drawn_at: datetime
    audio_available: bool


class DrawResult(Receipt):
    request_id: UUID


class HistoryEntry(Receipt):
    title: str
    group_name: str
    accessible: bool
    available_until: datetime | None


class PersonalDraws(Stock):
    title: str
    status: str
    timezone: str
    starts_at: datetime | None
    ends_at: datetime | None
    available_until: datetime | None
    can_draw: bool
    results: Sequence[DrawResult]
    result: DrawResult | None
