"""A saved model_revision pins the identity, renderer and encoding together."""

import re
from collections.abc import KeysView
from pathlib import PurePosixPath
from typing import Protocol

from data.audio import glaslab
from data.audio.jobs import RecordingJob, SynthesisRequest, is_leased
from domain.entities.recordings import RecordingIdentity, RecordingMetadata
from domain.policies.recordings import RecordingFailure


class RecordingFormat(Protocol):
    MODEL_REVISION: str
    EXTENSION: str
    MEDIA_TYPE: str
    # Versions using the same upstream quota must share the same key.
    BACKOFF_KEY: str

    def fingerprint(self, row: RecordingIdentity) -> str: ...
    def matches_fingerprint(self, row: RecordingMetadata | RecordingJob) -> bool: ...
    def catalog_key(self, row: SynthesisRequest) -> str: ...
    def synthesize(self, row: SynthesisRequest) -> tuple[bytes, int]: ...
    def validate_audio(self, data: bytes) -> tuple[bytes, int]: ...


class CurrentFormat(RecordingFormat, Protocol):
    """Only the current revision needs to publish voices and samples."""

    def sample_key(self, voice: str) -> str: ...
    def sample_audio(self, voice: str, *, scheduled: bool) -> tuple[bytes, int]: ...
    def fetch_voices(self) -> dict[str, str]: ...


class RecordingFormats:
    """Only new events, voice samples and catalog prewarming use the default."""

    def __init__(self, current: CurrentFormat, *previous: RecordingFormat):
        self.current = current
        self._by_revision: dict[str, RecordingFormat] = {}
        self._media: dict[str, str] = {}
        for adapter in (current, *previous):
            revision, extension = adapter.MODEL_REVISION, adapter.EXTENSION
            if (
                not revision.strip()
                or revision == "unprepared"
                or revision in self._by_revision
            ):
                raise ValueError("Invalid or duplicate recording revision")
            if not re.fullmatch(r"\.[a-z0-9]+", extension):
                raise ValueError("Invalid recording extension")
            if (
                self._media.setdefault(extension, adapter.MEDIA_TYPE)
                != adapter.MEDIA_TYPE
            ):
                raise ValueError("Conflicting recording media types")
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*-backoff", adapter.BACKOFF_KEY):
                raise ValueError("Invalid provider backoff key")
            self._by_revision[revision] = adapter

    @property
    def revisions(self) -> KeysView[str]:
        return self._by_revision.keys()

    @property
    def backoffs(self) -> dict[str, str]:
        return {
            revision: adapter.BACKOFF_KEY
            for revision, adapter in self._by_revision.items()
        }

    def for_revision(self, revision: str) -> RecordingFormat:
        try:
            return self._by_revision[revision]
        except KeyError:
            raise RecordingFailure("model_mismatch", permanent=True) from None

    def for_job(self, row: SynthesisRequest) -> RecordingFormat:
        adapter = self.for_revision(row["model_revision"])
        # Prewarming has no asset. A leased asset must match before any I/O.
        if is_leased(row) and not adapter.matches_fingerprint(row):
            raise RecordingFailure("stale_job", permanent=True)
        return adapter

    def matches_fingerprint(self, row: RecordingMetadata) -> bool:
        adapter = self._by_revision.get(row["model_revision"])
        key = row.get("object_key")
        return (
            adapter is not None
            and (row.get("status") != "ready" or bool(key))
            and (not key or key.endswith(adapter.EXTENSION))
            and adapter.matches_fingerprint(row)
        )

    @property
    def extensions(self) -> tuple[str, ...]:
        return tuple(self._media)

    def sample_key(self, voice: str) -> str:
        key = self.current.sample_key(voice)
        if not re.fullmatch(
            r"sample-[a-zA-Z0-9_-]+\.[a-z0-9]+", key
        ) or not key.endswith(self.current.EXTENSION):
            raise RecordingFailure("invalid_sample_key", permanent=True)
        return key

    def media_type(self, key: str) -> str:
        try:
            return self._media[PurePosixPath(key).suffix]
        except KeyError:
            raise OSError("Unrecognized recording extension") from None


registry = RecordingFormats(glaslab)


def matches_fingerprint(row: RecordingMetadata) -> bool:
    return registry.matches_fingerprint(row)
