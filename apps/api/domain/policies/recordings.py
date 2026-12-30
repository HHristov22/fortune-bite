"""Recording queue limits and retry decisions."""

from collections.abc import Container, Iterable
from dataclasses import dataclass

from domain.errors import ErrorKind, fail


def require_capacity(pending: int, count: int) -> None:
    if pending + count > 1000:
        fail(
            ErrorKind.RATE_LIMITED,
            "queue_full",
            "Все още озвучаваме други късмети. Опитай пак след малко.",
        )


def require_supported_models(
    revisions: Iterable[str], supported: Container[str]
) -> None:
    if any(revision not in supported for revision in revisions):
        fail(
            ErrorKind.CONFLICT,
            "model_version",
            "Не можем да направим нови записи за тази баница с избрания глас.",
        )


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
    if error.code == "provider_paused":
        return RetryDecision(False, max(1, error.delay), refund_attempt=True)
    if error.code == "catalog_busy":
        return RetryDecision(False, 5, refund_attempt=True)
    failed = error.permanent or attempts + 1 >= maximum
    delay = max(error.delay, (2, 8, 30)[min(2, attempts)] + jitter)
    return RetryDecision(failed, delay, shared_backoff=error.shared_backoff)
