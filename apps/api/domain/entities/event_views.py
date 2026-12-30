"""Named results and write sets for occasions, fortunes and moderation."""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal, NotRequired, TypedDict
from uuid import UUID

from domain.entities.stock import Stock
from domain.occasion import AudioMode, WriterMode

EventStatus = Literal[
    "draft", "collecting", "preparing", "ready", "scheduled", "open", "closed"
]


class EventView(Stock):
    id: UUID
    group_id: UUID
    title: str
    version: int
    target_count: int
    count: int
    timezone: str
    source_mode: Literal["manual", "builtin", "mixed"]
    status: EventStatus
    starts_at: datetime | None
    ends_at: datetime | None
    voice_id: str
    audio_mode: AudioMode
    writer_mode: WriterMode
    read_only: bool
    is_owner: bool


class PastEventPage(TypedDict):
    items: list[EventView]
    next_before: UUID | None


type EventListing = Sequence[EventView] | PastEventPage


class ReadableEvent(TypedDict):
    group_id: UUID
    has_legacy: bool


class MemberCounts(TypedDict):
    member_count: int
    drawn_count: int


class FortuneVersion(TypedDict):
    source: Literal["builtin", "manual"]
    author_id: UUID | None
    content_version: int


class FortuneView(FortuneVersion):
    id: UUID
    display_text: str
    author_name: str | None
    drawn: bool


class ProposalView(TypedDict):
    id: UUID
    display_text: str
    author_name: str
    source: Literal["builtin", "manual"]


class EventDetailsView(EventView):
    has_legacy: bool
    can_manage: bool
    proposals: Sequence[ProposalView]


class ContributionsView(EventDetailsView):
    fortunes: Sequence[FortuneView]


class ManagementView(ContributionsView, MemberCounts):
    pass


class CatalogChoice(TypedDict):
    id: UUID
    content_version: int
    display_text: str
    added: bool


class CatalogEntry(TypedDict):
    """Only the locked catalog selection includes the reading and deduplication key."""

    id: UUID
    content_version: int
    display_text: str
    spoken_text: str | None
    normalized_key: str


class ProposalForApproval(TypedDict):
    user_id: UUID
    builtin_id: UUID | None
    display_text: str
    spoken_text: str | None


class FilledEvent(EventView):
    added: int
    proposed: int


class SettingsUpdate(TypedDict):
    voice_id: str
    audio_mode: AudioMode
    ends_at: NotRequired[datetime]
