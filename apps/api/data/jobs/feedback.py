"""Bounded outbox worker. Each recipient is claimed and settled independently."""

import logging
import time
from email.utils import parseaddr
from typing import Literal, TypedDict

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import Connection, text

from config.settings import env, local
from data.database.runtime import configured, engine
from data.mail.delivery import IDEMPOTENT_BACKENDS
from data.mail.feedback import deliver_feedback
from data.models.feedback import (
    Audience,
    ClaimedDelivery,
    DueDelivery,
    OwnerDelivery,
    SenderDelivery,
)
from data.projections import ProjectionError, project, project_optional
from domain.entities.feedback import MAX_RATING, MIN_RATING
from domain.policies.delivery import (
    MAX_AGE_HOURS,
    MAX_ATTEMPTS,
    DeliveryState,
    PriorOutcome,
    delivery_outcome,
    prior_outcome,
)

log = logging.getLogger("uvicorn.error")


def available_backend() -> str | None:
    if not configured():
        return None
    backend = env.get("MAIL_BACKEND")
    port = env.get("SMTP_PORT", "")
    if backend == "mailpit" and not (
        local
        and env.get("SMTP_HOST")
        and 1 <= len(port) <= 5
        and port.isascii()
        and port.isdecimal()
        and 1 <= int(port) <= 65535
        and env.get("SMTP_FROM")
    ):
        return None
    return backend


def owner_address() -> str | None:
    backend = available_backend()
    if not backend:
        return None
    if backend == "mailpit":
        sender = env["SMTP_FROM"]
    elif backend == "gmail":
        sender = env["GMAIL_USER"]
    else:
        sender = env["MAIL_FROM"]
    try:
        owner = validate_email(
            env.get("FEEDBACK_TO_EMAIL", sender if backend == "gmail" else "").strip(),
            check_deliverability=False,
            allow_smtputf8=False,
            test_environment=local and backend == "mailpit",
        ).normalized
        source = validate_email(
            parseaddr(sender)[1],
            check_deliverability=False,
            allow_smtputf8=False,
            test_environment=local and backend == "mailpit",
        ).normalized
    except EmailNotValidError:
        return None
    # The public Gmail sender doubles as the site's feedback inbox.
    return (
        owner if backend == "gmail" or source.casefold() != owner.casefold() else None
    )


def owner_for(email: str) -> str | None:
    owner = owner_address()
    if env.get("APP_ENV") == "preview" and not {owner, email}.issubset(
        env.get("PREVIEW_RECIPIENTS", "").split(",")
    ):
        return None
    return owner


class _Skipped(TypedDict):
    audience: Audience
    state: PriorOutcome | Literal["pending"]


def claim(key: bytes | None) -> ClaimedDelivery | _Skipped | None:
    # Leave unrelated providers' deliveries available to compatible workers.
    # Expiry, exhausted budgets and ambiguous SMTP leases still need settlement
    # even when the previous provider is no longer configured.
    backend = available_backend()
    with engine.begin() as conn:
        job = project_optional(
            DueDelivery,
            conn.execute(
                text("""
                SELECT submission,audience,state,attempts,backend,
                       created_at <= now() - :hours * interval '1 hour' AS expired
                FROM feedback_outbox
                WHERE due_at<=now() AND (cast(:key AS bytea) IS NULL OR submission=:key)
                  AND (backend=:backend OR attempts>=:maximum
                    OR created_at <= now() - :hours * interval '1 hour'
                    OR (state='sending' AND backend<>ALL(CAST(:replay_safe AS text[]))))
                ORDER BY due_at,audience LIMIT 1 FOR UPDATE SKIP LOCKED
                """),
                {
                    "key": key,
                    "backend": backend,
                    "replay_safe": list(IDEMPOTENT_BACKENDS),
                    "maximum": MAX_ATTEMPTS,
                    "hours": MAX_AGE_HOURS,
                },
            )
            .mappings()
            .first(),
        )
        if not job:
            return None
        outcome = prior_outcome(
            previous=job["state"],
            expired=job["expired"],
            attempts=job["attempts"],
            replay_safe=job["backend"] in IDEMPOTENT_BACKENDS,
        )
        if outcome:
            settle(conn, job, outcome)
            return {"audience": job["audience"], "state": outcome}
        row = (
            conn.execute(
                text("""
                UPDATE feedback_outbox SET state='sending',attempts=attempts+1,
                      due_at=now()+interval '3 minutes'
                WHERE submission=:submission AND audience=:audience
                RETURNING submission,audience,state,attempts,reference,recipient,payload,created_at
                """),
                {"submission": job["submission"], "audience": job["audience"]},
            )
            .mappings()
            .one()
        )
        try:
            if job["audience"] == "owner":
                delivery = project(OwnerDelivery, row)
                rating = delivery["payload"].get("rating")
                if rating is not None and not MIN_RATING <= rating <= MAX_RATING:
                    raise ProjectionError("Invalid saved rating")
                return delivery
            return project(SenderDelivery, row)
        except ProjectionError:
            # One malformed legacy payload must not starve other recipients.
            # Keep the short lease delay, restore the original state/budget and
            # never extend the original retention window or log the payload.
            conn.execute(
                text("""UPDATE feedback_outbox SET state=:state,attempts=:attempts,
                         due_at=least(due_at,created_at+:hours*interval '1 hour')
                         WHERE submission=:submission AND audience=:audience"""),
                {**job, "hours": MAX_AGE_HOURS},
            )
            log.error(
                "feedback_delivery audience=%s state=invalid_projection",
                job["audience"],
            )
            return {"audience": job["audience"], "state": "pending"}


def settle(
    conn: Connection,
    job: DueDelivery | ClaimedDelivery,
    state: DeliveryState,
    delay: int | None = None,
) -> None:
    conn.execute(
        text("""
        UPDATE feedback_outbox SET state=:outcome,
            due_at=CASE WHEN :retry THEN now()+:seconds * interval '1 second' END,
            payload=CASE WHEN :retry THEN payload END,
            recipient=CASE WHEN :retry THEN recipient END
        WHERE submission=:submission AND audience=:audience AND attempts=:attempts AND state=:previous
        """),
        dict(
            outcome=state,
            retry=delay is not None,
            seconds=delay,
            submission=job["submission"],
            audience=job["audience"],
            attempts=job["attempts"],
            previous=job["state"],
        ),
    )


def drain(key: bytes | None = None) -> None:
    if key is None:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "DELETE FROM feedback_outbox WHERE created_at<now()-interval '48 hours' AND due_at IS NULL"
                )
            )
    deadline = time.monotonic() + 15
    for _ in range(2 if key else 10):
        if time.monotonic() >= deadline or not (job := claim(key)):
            break
        if job["state"] == "sending":
            state, delay = delivery_outcome(
                deliver_feedback(job, local=local), job["attempts"]
            )
            with engine.begin() as conn:
                settle(conn, job, state, delay)
        else:
            state = job["state"]
        if state in ("unknown", "failed"):
            log.error("feedback_delivery audience=%s state=%s", job["audience"], state)
