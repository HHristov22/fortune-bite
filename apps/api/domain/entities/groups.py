"""Values passed between group use cases and persistence."""

from dataclasses import dataclass
from datetime import date
from typing import Literal
from uuid import UUID

from domain.occasion import AudioMode, WriterMode
from domain.voice_selection import Voice


@dataclass(frozen=True, slots=True)
class TableSettings:
    name: str
    kind: Literal["family", "friends", "community"]
    default_voice_id: Voice
    ends_on: date
    audio_mode: AudioMode
    writer_mode: WriterMode


@dataclass(frozen=True, slots=True)
class InvitationCode:
    id: UUID
    max_uses: int | None
    uses: int

    @property
    def exhausted(self) -> bool:
        return self.max_uses is not None and self.uses >= self.max_uses


@dataclass(frozen=True, slots=True)
class Recipient:
    id: UUID
    username: str
