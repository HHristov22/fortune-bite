"""Public and private fortune response contracts."""

from collections.abc import Mapping
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator


class DrawRequest(BaseModel):
    request_id: UUID = UUID(int=0)
    model_config = ConfigDict(extra="forbid")


class Result(BaseModel):
    request_id: UUID | None = None
    draw_id: UUID
    event_id: UUID
    display_text: str
    source: Literal["builtin", "manual"]
    author_name: str | None
    drawn_at: datetime
    audio_url: str | None

    @model_validator(mode="before")
    @classmethod
    def playback_link(cls, record):
        if not isinstance(record, Mapping) or "audio_available" not in record:
            return record
        url = (
            f"/api/v1/events/{record['event_id']}/me/audio?draw_id={record['draw_id']}"
            if record["audio_available"]
            else None
        )
        return {**record, "audio_url": url}


class ArchivedFortune(BaseModel):
    recipient_name: str | None
    display_text: str
    source: Literal["builtin", "manual"]
    author_name: str | None
    audio_url: str | None


class History(Result):
    title: str
    group_name: str
    available_until: datetime | None
    accessible: bool


class Personal(BaseModel):
    title: str
    status: str
    timezone: str
    starts_at: datetime | None
    ends_at: datetime | None
    available_until: datetime | None
    can_draw: bool
    pending: int
    failed: int
    total: int
    remaining: int
    results: list[Result]
    result: Result | None
