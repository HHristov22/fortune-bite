from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from domain.inputs import Input, ManualFortune
from domain.occasion import AudioMode, WriterMode, calendar_day
from domain.policies.contributions import MAX_FORTUNES
from domain.voice_selection import Voice

Version = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]


class Action(Input):
    expected_version: Version


class Fill(Action):
    builtin_ids: list[UUID] = Field(min_length=1, max_length=MAX_FORTUNES)
    expected_approval: bool | None = Field(default=None, strict=True)


class Collect(Action):
    confirm: bool = Field(default=False, strict=True)
    draft: bool = Field(default=False, strict=True)


class Publish(Action):
    mode: Literal["now"] = "now"


class Writers(Input):
    writer_mode: WriterMode


class SetWriters(Action, Writers):
    pass


class EventSettings(Input):
    writers: Writers | None = None
    voice_id: Voice | None = None
    ends_on: date | SkipJsonSchema[None] = Field(
        default_factory=lambda: None,
        description="Only to set the first deadline of an undated legacy draft.",
    )
    audio_mode: AudioMode | None = None

    validate_day = field_validator("ends_on", mode="before")(calendar_day)


class Edit(EventSettings, Action):
    pass


class FortuneContent(ManualFortune):
    expected_audio_mode: AudioMode | None = None


class Write(FortuneContent):
    expected_approval: bool | None = Field(default=None, strict=True)


class Revise(FortuneContent):
    content_version: Version


@dataclass(frozen=True, slots=True)
class EventState:
    """Snapshot protected by the event lock for the duration of a command."""

    id: UUID
    group_id: UUID
    version: int
    ends_at: datetime | None
    status: str
    audio_mode: AudioMode
    voice_id: str
    writer_mode: WriterMode
