"""Metadata needed to verify a recording and control playback."""

from datetime import datetime
from decimal import Decimal
from typing import Literal, TypedDict
from uuid import UUID


class VoiceInfo(TypedDict):
    id: str
    label: str


class AudioAccess(TypedDict):
    version: int
    status: str
    ends_at: datetime | None
    role: str


class Reading(TypedDict):
    spoken_text: str
    voice_id: str
    model_revision: str
    speed: Decimal
    melody: Decimal


class RecordingIdentity(Reading):
    event_id: UUID
    fortune_id: UUID
    content_version: int


type AssetStatus = Literal["ready", "failed", "pending"]


class RecordingMetadata(RecordingIdentity):
    # The outer join also returns fortunes not yet assigned an asset.
    fingerprint: str | None
    status: AssetStatus | None
    object_key: str | None


class RecordingVersion(RecordingMetadata):
    builtin_id: UUID | None
    author_id: UUID | None
    asset_id: UUID | None
    last_error_code: str | None
