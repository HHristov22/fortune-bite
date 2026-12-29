import json

from sqlalchemy import text

from config.settings import env
from data.database.runtime import consume_limit
from domain.interfaces.feedback import Submission


class PostgresFeedbackOutbox:
    def __init__(self, db):
        self.db = db

    def reserve(self, user_id, maximum, seconds):
        consume_limit(self.db, "feedback:" + str(user_id), maximum, seconds)

    def previous(self, key):
        # Serialize retries even before the first transaction becomes visible.
        self.db.execute(
            text("SELECT pg_advisory_xact_lock(:lock)"),
            {"lock": int.from_bytes(key[:8], signed=True)},
        )
        row = self.db.execute(
            text(
                "SELECT fingerprint,reference FROM feedback_outbox WHERE submission=:key AND audience='owner'"
            ),
            {"key": key},
        ).first()
        return Submission(*row) if row else None

    def enqueue(self, key, fingerprint, ref, deliveries):
        self.db.execute(
            text("""
            INSERT INTO feedback_outbox(submission,fingerprint,reference,audience,recipient,backend,payload)
            VALUES (:key,:fingerprint,:ref,:audience,:recipient,:backend,cast(:payload as jsonb))
            """),
            [
                dict(
                    key=key,
                    fingerprint=fingerprint,
                    ref=ref,
                    backend=env["MAIL_BACKEND"],
                    audience=audience,
                    recipient=email,
                    payload=json.dumps(content),
                )
                for audience, email, content in deliveries
            ],
        )
