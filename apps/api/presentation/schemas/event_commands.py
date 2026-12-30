"""Validate HTTP requests and translate them into immutable event commands."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from domain.entities import events as commands
from domain.inputs import MAX_DISPLAY_LENGTH
from domain.occasion import AudioMode, WriterMode
from domain.policies.contributions import MAX_FORTUNES
from presentation.schemas.inputs import Input, Voice, calendar_day

Version = Annotated[int, Field(strict=True, ge=1, le=commands.MAX_VERSION)]


class Action(Input):
    expected_version: Version

    def to_domain(self) -> commands.Action:
        return commands.Action(expected_version=self.expected_version)


class Fill(Action):
    builtin_ids: list[UUID] = Field(min_length=1, max_length=MAX_FORTUNES)
    builtin_versions: dict[UUID, Version] | None = Field(
        default=None, max_length=MAX_FORTUNES
    )
    expected_approval: bool | None = Field(default=None, strict=True)

    def to_domain(self) -> commands.Fill:
        return commands.Fill(
            expected_version=self.expected_version,
            builtin_ids=tuple(self.builtin_ids),
            builtin_versions=tuple(self.builtin_versions.items())
            if self.builtin_versions is not None
            else None,
            expected_approval=self.expected_approval,
        )


class Collect(Action):
    confirm: bool = Field(default=False, strict=True)
    draft: bool = Field(default=False, strict=True)

    def to_domain(self) -> commands.Collect:
        return commands.Collect(
            expected_version=self.expected_version,
            confirm=self.confirm,
            draft=self.draft,
        )


class Publish(Action):
    mode: Literal["now"] = "now"


class Writers(Input):
    writer_mode: WriterMode


class SetWriters(Action, Writers):
    def to_domain(self) -> commands.SetWriters:
        return commands.SetWriters(
            expected_version=self.expected_version, writer_mode=self.writer_mode
        )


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
    def to_domain(self) -> commands.Edit:
        supplied = self.model_fields_set
        return commands.Edit(
            expected_version=self.expected_version,
            writer_mode=self.writers.writer_mode if self.writers else None,
            ends_on=self.ends_on,
            voice_id=self.voice_id
            if "voice_id" in supplied
            else commands.Omitted.VALUE,
            audio_mode=self.audio_mode
            if "audio_mode" in supplied
            else commands.Omitted.VALUE,
        )


class FortuneContent(Input):
    display_text: Annotated[str, Field(min_length=1, max_length=MAX_DISPLAY_LENGTH)]
    expected_audio_mode: AudioMode | None = None


class Write(FortuneContent):
    expected_approval: bool | None = Field(default=None, strict=True)

    def to_domain(self) -> commands.Write:
        return commands.Write(
            display_text=self.display_text,
            expected_audio_mode=self.expected_audio_mode,
            expected_approval=self.expected_approval,
        )


class Revise(FortuneContent):
    content_version: Version

    def to_domain(self) -> commands.Revise:
        return commands.Revise(
            display_text=self.display_text,
            expected_audio_mode=self.expected_audio_mode,
            content_version=self.content_version,
        )
