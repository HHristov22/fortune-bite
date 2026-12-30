"""Immutable inputs and snapshots for event operations."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum, auto
from typing import get_args
from uuid import UUID

from domain.inputs import ManualFortune
from domain.occasion import AudioMode, WriterMode
from domain.policies.contributions import MAX_FORTUNES
from domain.voice_selection import VOICE_ID_PATTERN, Voice

MAX_VERSION = 2**63 - 1
_WRITER_MODES = get_args(WriterMode)
_AUDIO_MODES = get_args(AudioMode)


def _check_approval(value: bool | None) -> None:
    if value is not None and not isinstance(value, bool):
        raise ValueError("Invalid approval flag")


def _check_version(value: int) -> None:
    if type(value) is not int or not 1 <= value <= MAX_VERSION:
        raise ValueError("Invalid version")


@dataclass(frozen=True, slots=True, kw_only=True)
class Action:
    expected_version: int

    def __post_init__(self) -> None:
        _check_version(self.expected_version)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill(Action):
    builtin_ids: tuple[UUID, ...]
    builtin_versions: tuple[tuple[UUID, int], ...] | None = None
    expected_approval: bool | None = None

    def __post_init__(self) -> None:
        Action.__post_init__(self)
        _check_approval(self.expected_approval)
        ids = tuple(self.builtin_ids)
        if not 1 <= len(ids) <= MAX_FORTUNES or not all(
            isinstance(item, UUID) for item in ids
        ):
            raise ValueError("Invalid catalog selection")
        object.__setattr__(self, "builtin_ids", ids)
        if self.builtin_versions is not None:
            versions = tuple((key, version) for key, version in self.builtin_versions)
            for _, version in versions:
                _check_version(version)
            object.__setattr__(self, "builtin_versions", versions)


@dataclass(frozen=True, slots=True, kw_only=True)
class Collect(Action):
    confirm: bool = False
    draft: bool = False

    def __post_init__(self) -> None:
        Action.__post_init__(self)
        if not isinstance(self.confirm, bool) or not isinstance(self.draft, bool):
            raise ValueError("Invalid collection flags")


@dataclass(frozen=True, slots=True, kw_only=True)
class SetWriters(Action):
    writer_mode: WriterMode

    def __post_init__(self) -> None:
        Action.__post_init__(self)
        if self.writer_mode not in _WRITER_MODES:
            raise ValueError("Invalid writer mode")


class Omitted(Enum):
    """Distinguish a setting left unchanged from an explicit request to clear it."""

    VALUE = auto()


@dataclass(frozen=True, slots=True, kw_only=True)
class Edit(Action):
    writer_mode: WriterMode | None = None
    voice_id: Voice | None | Omitted = Omitted.VALUE
    ends_on: date | None = None
    audio_mode: AudioMode | None | Omitted = Omitted.VALUE

    def __post_init__(self) -> None:
        Action.__post_init__(self)
        if self.writer_mode is not None and self.writer_mode not in _WRITER_MODES:
            raise ValueError("Invalid writer mode")
        if self.ends_on is not None and type(self.ends_on) is not date:
            raise ValueError("Invalid deadline")
        mode = self.audio_mode
        if mode not in (None, Omitted.VALUE) and mode not in _AUDIO_MODES:
            raise ValueError("Invalid audio mode")
        voice = self.voice_id
        if (
            voice is not None
            and voice is not Omitted.VALUE
            and (
                not isinstance(voice, str) or not re.fullmatch(VOICE_ID_PATTERN, voice)
            )
        ):
            raise ValueError("Invalid voice")


@dataclass(frozen=True, slots=True, kw_only=True)
class FortuneContent(ManualFortune):
    expected_audio_mode: AudioMode | None = None

    def __post_init__(self) -> None:
        ManualFortune.__post_init__(self)
        mode = self.expected_audio_mode
        if mode is not None and mode not in _AUDIO_MODES:
            raise ValueError("Invalid audio mode")


@dataclass(frozen=True, slots=True, kw_only=True)
class Write(FortuneContent):
    expected_approval: bool | None = None

    def __post_init__(self) -> None:
        FortuneContent.__post_init__(self)
        _check_approval(self.expected_approval)


@dataclass(frozen=True, slots=True, kw_only=True)
class Revise(FortuneContent):
    content_version: int

    def __post_init__(self) -> None:
        FortuneContent.__post_init__(self)
        _check_version(self.content_version)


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
