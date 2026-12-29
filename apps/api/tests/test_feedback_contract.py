"""Feedback contracts with no real delivery or database connection."""

from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from data.jobs import feedback
from data.mail.delivery import IDEMPOTENT_BACKENDS
from data.projections import ProjectionError
from data.repositories.feedback import PostgresFeedbackOutbox
from domain.entities.feedback import Feedback
from domain.interfaces.feedback import FeedbackOutbox, Submission
from domain.policies.delivery import prior_outcome
from presentation.schemas.feedback import FeedbackInput


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "opinion", "area": None},
        {"kind": "idea", "area": None},
        {"kind": "idea", "rating": None},
        {"kind": "problem", "area": "draw", "rating": None},
        {"kind": "problem", "area": None},
        {"kind": "idea", "message": "  "},
    ],
)
def test_http_validation_rejects_empty_feedback_and_unexpected_null_keys(fields):
    body = {"request_id": str(uuid4()), "message": "Отзив", **fields}
    with pytest.raises(ValidationError):
        FeedbackInput.model_validate(body)


def test_http_opinion_can_omit_rating_or_send_null():
    request_id = uuid4()
    body = {"request_id": str(request_id), "kind": "opinion", "message": " Добре "}
    expected = Feedback(request_id, "opinion", message="Добре")
    assert FeedbackInput.model_validate(body).to_domain() == expected
    assert FeedbackInput.model_validate(body | {"rating": None}).to_domain() == expected


def test_conversion_preserves_the_original_receipt_text():
    body = {
        "request_id": str(uuid4()),
        "kind": "idea",
        "message": "\u2004\x1cИдея\x1f ",
    }
    request = FeedbackInput.model_validate(body)
    assert request.to_domain().message == request.message == "\x1cИдея\x1f"


def test_receipt_columns_are_identified_by_name_and_missing_fields_are_rejected():
    db = Mock()
    result = db.execute.return_value.mappings.return_value
    result.first.return_value = {"reference": "FB-123", "fingerprint": b"private"}
    outbox = PostgresFeedbackOutbox(db)
    assert outbox.previous(b"key") == Submission(b"private", "FB-123")
    result.first.return_value = {"reference": "FB-123", "renamed": b"private"}
    with pytest.raises(ProjectionError) as exc:
        outbox.previous(b"key")
    assert "private" not in str(exc.value) and "FB-123" not in str(exc.value)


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
    [("mailpit", "unknown"), ("gmail", "unknown"), ("resend", None)],
)
def test_interrupted_delivery_requires_idempotent_transport(backend, outcome):
    assert (
        prior_outcome(
            previous="sending",
            expired=False,
            attempts=2,
            replay_safe=backend in IDEMPOTENT_BACKENDS,
        )
        == outcome
    )


@pytest.mark.parametrize("port", ["0", "65536", "²", "000001", ""])
def test_invalid_local_port_never_claims_a_delivery(monkeypatch, port):
    monkeypatch.setenv("MAIL_BACKEND", "mailpit")
    monkeypatch.setattr(feedback, "configured", lambda: True)
    monkeypatch.setattr(feedback, "local", True)
    monkeypatch.setenv("SMTP_HOST", "localhost")
    monkeypatch.setenv("SMTP_FROM", "test@example.test")
    monkeypatch.setenv("SMTP_PORT", port)
    assert feedback.available_backend() is None
    monkeypatch.setenv("SMTP_PORT", "1025")
    assert feedback.available_backend() == "mailpit"


def test_an_incomplete_local_transport_cannot_claim_mail(monkeypatch):
    monkeypatch.setenv("MAIL_BACKEND", "mailpit")
    monkeypatch.setattr(feedback, "configured", lambda: True)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert feedback.available_backend() is None


@pytest.mark.parametrize("expired,attempts", [(True, 1), (False, 5), (False, 6)])
def test_interrupted_delivery_keeps_uncertainty_past_retry_limits(expired, attempts):
    args = dict(previous="sending", attempts=attempts, expired=expired)
    assert prior_outcome(**args, replay_safe=False) == "unknown"
    assert prior_outcome(**args, replay_safe=True) == "failed"
