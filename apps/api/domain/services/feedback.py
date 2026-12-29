"""Admission, idempotency and safe retries for both copies of a submission."""

import hmac
import json
import secrets
from collections.abc import Callable

from domain.entities.feedback import Feedback
from domain.errors import ErrorKind, fail
from domain.interfaces.feedback import (
    ConfirmationPayload,
    FeedbackAuthor,
    FeedbackOutbox,
    OwnerPayload,
)
from domain.security import digest


class FeedbackService:
    def __init__(
        self,
        outbox: FeedbackOutbox,
        pepper: bytes,
        owner_for: Callable[[str], str | None],
    ):
        self.outbox = outbox
        self.pepper = pepper
        self.owner_for = owner_for

    def submit(self, user: FeedbackAuthor, data: Feedback) -> tuple[str, bytes | None]:
        if not user["email"] or not user["email_verified"]:
            fail(
                ErrorKind.FORBIDDEN,
                "email_unverified",
                "Потвърди имейла си, за да изпратиш отзива.",
            )
        key = digest(f"feedback:{user['id']}:{data.request_id}")
        # Older receipts include an empty message for a rating-only opinion.
        payload: OwnerPayload = {"kind": data.kind, "message": data.message}
        if data.rating is not None:
            payload["rating"] = data.rating
        if data.area is not None:
            payload["area"] = data.area
        fingerprint = hmac.digest(
            self.pepper,
            json.dumps(payload, sort_keys=True).encode(),
            "sha256",
        )
        previous = self.outbox.previous(key)
        if previous:
            if previous.fingerprint != fingerprint:
                fail(
                    ErrorKind.CONFLICT,
                    "feedback_conflict",
                    "Отзивът вече е изпратен с друго съдържание.",
                )
            return previous.reference, None
        owner = self.owner_for(user["email"])
        if not owner:
            fail(
                ErrorKind.UNAVAILABLE,
                "mail_unavailable",
                "В момента не можем да приемем отзива. Опитай отново по-късно.",
            )
        self.outbox.reserve(user["id"], 5, 600)
        ref = "FB-" + secrets.token_hex(6).upper()
        self.outbox.enqueue(
            key=key,
            fingerprint=fingerprint,
            reference=ref,
            deliveries=[
                ("owner", owner, payload),
                ("sender", user["email"], ConfirmationPayload(kind=data.kind)),
            ],
        )
        return ref, key
