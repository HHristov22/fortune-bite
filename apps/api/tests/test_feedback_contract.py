"""Outbox contracts with no real delivery or database connection."""

from unittest.mock import Mock

import pytest

from data.jobs import feedback
from data.repositories.feedback import PostgresFeedbackOutbox
from domain.interfaces.feedback import FeedbackOutbox
from domain.policies.delivery import prior_outcome


def test_outbox_accepts_protocol_keywords(monkeypatch):
    monkeypatch.setenv("MAIL_BACKEND", "mailpit")
    db = Mock()
    outbox: FeedbackOutbox = PostgresFeedbackOutbox(db)
    outbox.enqueue(
        key=b"key",
        fingerprint=b"fingerprint",
        reference="FB-123",
        deliveries=[("sender", "sender@example.test", {"kind": "idea"})],
    )
    db.execute.assert_called_once()
    (row,) = db.execute.call_args.args[1]
    assert row["ref"] == "FB-123"


@pytest.mark.parametrize(
    "backend,outcome",
    [("mailpit", "unknown"), ("gmail", "unknown"), ("resend", "sent")],
)
def test_interrupted_delivery_requires_idempotent_transport(
    monkeypatch, backend, outcome
):
    monkeypatch.setenv("MAIL_BACKEND", backend)
    monkeypatch.setattr(feedback, "configured", lambda: True)
    deliver = Mock(return_value="sent")
    monkeypatch.setattr(feedback, "deliver_feedback", deliver)
    job = dict(previous="sending", backend=backend, attempts=2, expired=False)
    assert feedback.send(job) == outcome
    assert deliver.call_count == int(outcome == "sent")


def test_replay_safety_applies_to_original_transport(monkeypatch):
    monkeypatch.setenv("MAIL_BACKEND", "resend")
    job = dict(previous="sending", backend="gmail", attempts=2, expired=False)
    assert feedback.send(job) == "unknown"


@pytest.mark.parametrize("expired,attempts", [(True, 1), (False, 6)])
def test_interrupted_delivery_keeps_uncertainty_past_retry_limits(expired, attempts):
    args = dict(previous="sending", attempts=attempts, expired=expired)
    assert prior_outcome(**args, replay_safe=False) == "unknown"
    assert prior_outcome(**args, replay_safe=True) == "failed"
