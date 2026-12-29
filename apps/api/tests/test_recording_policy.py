"""Scheduling decisions never need a database or network request."""

import pytest

from domain.errors import DomainError, ErrorKind
from domain.policies.recordings import (
    RecordingFailure,
    require_capacity,
    retry_decision,
)


@pytest.mark.parametrize(
    ("attempts", "delay", "failed"),
    [(0, 2.25, False), (1, 8.25, False), (2, 30.25, False), (3, 30.25, True)],
)
def test_retry_schedule(attempts, delay, failed):
    result = retry_decision(RecordingFailure("timeout"), attempts, 4, jitter=0.25)
    assert (result.delay, result.failed) == (delay, failed)
    assert not result.shared_backoff


def test_backoff_is_shared_even_after_the_last_attempt():
    result = retry_decision(RecordingFailure("glaslab_429", delay=40), 3, 4, jitter=0)
    assert result.shared_backoff and result.failed and result.delay == 40


def test_catalog_wait_does_not_consume_last_attempt():
    result = retry_decision(RecordingFailure("catalog_busy"), 3, 4, jitter=0)
    assert result.refund_attempt and not result.failed and result.delay == 5


def test_pending_work_includes_new_recordings():
    require_capacity(900, 100)
    with pytest.raises(DomainError) as error:
        require_capacity(900, 101)
    assert error.value.kind is ErrorKind.RATE_LIMITED
