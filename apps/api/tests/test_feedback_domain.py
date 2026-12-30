"""Feedback must remain valid without an HTTP request or a database."""

import hmac
import json
from dataclasses import FrozenInstanceError
from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from domain.entities.feedback import Feedback
from domain.interfaces.feedback import FeedbackOutbox, Submission
from domain.security import digest
from domain.services.feedback import FeedbackService


@pytest.mark.parametrize(
    "changes",
    [
        {"request_id": "invalid"},
        {"kind": "other"},
        {"message": None},
        {"message": " \n "},
        {"message": "a\x00b"},
        {"message": "я" * 801},
        {"rating": 0},
        {"rating": 6},
        {"rating": True},
        {"rating": 2.0},
        {"rating": "2"},
        {"area": "draw"},
        {"kind": "idea", "rating": 1},
        {"kind": "problem"},
        {"kind": "problem", "area": "invalid"},
        {"kind": "problem", "area": "draw", "rating": 5},
    ],
)
def test_invalid_feedback_cannot_be_constructed(changes):
    fields = {"request_id": uuid4(), "kind": "opinion", "message": "Добре"}
    with pytest.raises(ValueError):
        Feedback(**(fields | changes))


def test_normalized_feedback_is_immutable():
    feedback = Feedback(uuid4(), "idea", message="  Идея\n")
    assert feedback.message == "Идея"
    with pytest.raises(FrozenInstanceError):
        feedback.rating = 3  # type: ignore[misc]


@pytest.mark.parametrize(
    "fields,payload",
    [
        (
            {"kind": "opinion", "rating": 5},
            {"kind": "opinion", "rating": 5, "message": ""},
        ),
        ({"kind": "idea", "message": " Идея "}, {"kind": "idea", "message": "Идея"}),
        (
            {"kind": "problem", "message": " Грешка ", "area": "draw"},
            {"kind": "problem", "message": "Грешка", "area": "draw"},
        ),
    ],
)
def test_outbox_payload_and_earlier_receipts_remain_compatible(fields, payload):
    outbox = create_autospec(FeedbackOutbox, instance=True, spec_set=True)
    user = {"id": uuid4(), "email": "sender@example.test", "email_verified": True}
    service = FeedbackService(outbox, b"test", lambda _: "owner@example.test")
    feedback = Feedback(request_id=uuid4(), **fields)
    key = digest(f"feedback:{user['id']}:{feedback.request_id}")
    fingerprint = hmac.digest(
        b"test", json.dumps(payload, sort_keys=True).encode(), "sha256"
    )
    outbox.previous.side_effect = [None, Submission(fingerprint, "FB-OLD")]

    reference, submitted_key = service.submit(user, feedback)
    assert submitted_key == key
    assert service.submit(user, feedback) == ("FB-OLD", None)
    outbox.previous.assert_called_with(key)
    outbox.reserve.assert_called_once_with(user["id"], 5, 600)
    outbox.enqueue.assert_called_once_with(
        key=key,
        fingerprint=fingerprint,
        reference=reference,
        deliveries=[
            ("owner", "owner@example.test", payload),
            ("sender", user["email"], {"kind": feedback.kind}),
        ],
    )
