"""Choosing a reading and matching a recording without contacting a provider."""

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from domain.audio_identity import fingerprint as raw_fingerprint
from domain.errors import ErrorKind, fail
from domain.speech_text import prepare_speech


def require_capacity(pending: int, count: int) -> None:
    if pending + count > 1000:
        fail(
            ErrorKind.RATE_LIMITED,
            "queue_full",
            "Все още озвучаваме други късмети. Опитай пак след малко.",
        )


def require_current_model(revisions: Iterable[str], current: str) -> None:
    if any(revision != current for revision in revisions):
        fail(
            ErrorKind.CONFLICT,
            "model_version",
            "Не можем да направим нови записи за тази баница с избрания глас.",
        )


def fingerprint(row):
    """Key new jobs by the exact reading submitted to the speech service."""
    return raw_fingerprint({**row, "spoken_text": prepare_speech(row["spoken_text"])})


def matches_fingerprint(row):
    # Existing v1 audio and pending jobs predate automatic reading preparation.
    recorded = row["fingerprint"]
    return recorded == fingerprint(row) or recorded == raw_fingerprint(row)


def reading(row):
    if row.get("fingerprint") and row["fingerprint"] == raw_fingerprint(row):
        # A retry of an older asset must render the original reading.
        return unicodedata.normalize("NFC", row["spoken_text"])
    return prepare_speech(row["spoken_text"])


class RecordingFailure(Exception):
    """A stable diagnostic code and retry information for one job or the queue."""

    def __init__(
        self,
        code: str,
        permanent: bool = False,
        delay: float = 0,
        *,
        shared_backoff: bool = False,
    ):
        self.code = code
        self.permanent = permanent
        self.delay = delay
        self.shared_backoff = shared_backoff
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class RetryDecision:
    failed: bool
    delay: float
    shared_backoff: bool = False
    refund_attempt: bool = False


def retry_decision(
    error: RecordingFailure, attempts: int, maximum: int, *, jitter: float
) -> RetryDecision:
    """The attempt count excludes the current lease."""
    if error.code == "catalog_busy":
        return RetryDecision(False, 5, refund_attempt=True)
    failed = error.permanent or attempts + 1 >= maximum
    delay = max(error.delay, (2, 8, 30)[min(2, attempts)] + jitter)
    return RetryDecision(failed, delay, shared_backoff=error.shared_backoff)
