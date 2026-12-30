from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, computed_field

from domain.occasion import AudioMode, WriterMode
from domain.policies.contributions import MAX_FORTUNES, can_write
from presentation.schemas.inputs import Voice


class CatalogItem(BaseModel):
    id: UUID
    content_version: int
    display_text: str
    added: bool


class Event(BaseModel):
    id: UUID
    group_id: UUID
    title: str
    target_count: int
    source_mode: Literal["manual", "builtin", "mixed"]
    status: Literal[
        "draft", "collecting", "preparing", "ready", "scheduled", "open", "closed"
    ]
    version: int
    starts_at: datetime | None
    ends_at: datetime | None
    timezone: str
    voice_id: Voice
    audio_mode: AudioMode
    count: int
    total: int
    remaining: int
    pending: int
    failed: int
    read_only: bool
    writer_mode: WriterMode
    is_owner: bool

    @computed_field  # type: ignore[prop-decorator]  # Pydantic serializes the property.
    @property
    def can_write(self) -> bool:
        return can_write(self.status, self.ends_at, self.read_only)


class Fortune(BaseModel):
    id: UUID
    display_text: str
    author_name: str | None
    author_id: UUID | None
    source: Literal["builtin", "manual"]
    content_version: int
    drawn: bool


class Proposal(BaseModel):
    id: UUID
    source: Literal["builtin", "manual"]
    display_text: str
    author_name: str


class Details(Event):
    has_legacy: bool
    proposals: list[Proposal]


class Contributions(Details):
    fortunes: list[Fortune]
    can_manage: bool

    @computed_field  # type: ignore[prop-decorator]  # Pydantic serializes the property.
    @property
    def can_add(self) -> bool:
        return self.can_write and self.count < MAX_FORTUNES


class Management(Details):
    member_count: int
    fortunes: list[Fortune]
    drawn_count: int


class Filled(Event):
    added: int
    proposed: int


class ArchivePage(BaseModel):
    items: list[Event]
    next_before: UUID | None
