import json
from typing import TypedDict
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from config.settings import env
from data.database.runtime import consume_limit
from data.projections import project_optional
from domain.interfaces.feedback import Delivery, Submission


class _ReceiptRow(TypedDict):
    fingerprint: bytes
    reference: str


class PostgresFeedbackOutbox:
    def __init__(self, db: Session):
        self.db = db

    def reserve(self, user_id: UUID, maximum: int, seconds: int) -> None:
        consume_limit(self.db, "feedback:" + str(user_id), maximum, seconds)

    def previous(self, key: bytes) -> Submission | None:
        # Serialize retries even before the first transaction becomes visible.
        self.db.execute(
            text("SELECT pg_advisory_xact_lock(:lock)"),
            {"lock": int.from_bytes(key[:8], signed=True)},
        )
        row = (
            self.db.execute(
                text(
                    "SELECT fingerprint,reference FROM feedback_outbox WHERE submission=:key AND audience='owner'"
                ),
                {"key": key},
            )
            .mappings()
            .first()
        )
        receipt = project_optional(_ReceiptRow, row)
        return Submission(**receipt) if receipt else None

    def enqueue(
        self, key: bytes, fingerprint: bytes, reference: str, deliveries: list[Delivery]
    ) -> None:
        self.db.execute(
            text("""
            INSERT INTO feedback_outbox(submission,fingerprint,reference,audience,recipient,backend,payload)
            VALUES (:key,:fingerprint,:ref,:audience,:recipient,:backend,cast(:payload as jsonb))
            """),
            [
                dict(
                    key=key,
                    fingerprint=fingerprint,
                    ref=reference,
                    backend=env["MAIL_BACKEND"],
                    audience=audience,
                    recipient=email,
                    payload=json.dumps(content),
                )
                for audience, email, content in deliveries
            ],
        )
