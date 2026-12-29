"""Bounded outbox worker. Each recipient is claimed and settled independently."""

import logging
import time
from email.utils import parseaddr

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import text

from config.settings import env, local
from data.database.runtime import configured, engine
from data.mail.delivery import supports_idempotent_delivery
from data.mail.feedback import deliver_feedback
from domain.policies.delivery import delivery_outcome, prior_outcome

log = logging.getLogger("uvicorn.error")


def owner_address():
    if not configured():
        return None
    backend = env.get("MAIL_BACKEND")
    if backend == "mailpit":
        if not (
            local
            and env.get("SMTP_HOST")
            and env.get("SMTP_PORT", "").isdigit()
            and env.get("SMTP_FROM")
        ):
            return None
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


def owner_for(email):
    owner = owner_address()
    if env.get("APP_ENV") == "preview" and not {owner, email}.issubset(
        env.get("PREVIEW_RECIPIENTS", "").split(",")
    ):
        return None
    return owner


def claim(key):
    with engine.begin() as conn:
        return (
            conn.execute(
                text("""
          WITH next AS (
            SELECT submission,audience,state FROM feedback_outbox
            WHERE due_at<=now() AND (cast(:key AS bytea) IS NULL OR submission=:key)
            ORDER BY due_at,audience LIMIT 1 FOR UPDATE SKIP LOCKED
          )
          UPDATE feedback_outbox f SET state='sending',attempts=attempts+1,
            due_at=now()+interval '3 minutes'
          FROM next n WHERE f.submission=n.submission AND f.audience=n.audience
          RETURNING f.*,n.state AS previous, f.created_at < now()-interval '20 hours' AS expired
        """),
                {"key": key},
            )
            .mappings()
            .first()
        )


def send(job):
    if outcome := prior_outcome(
        previous=job["previous"],
        expired=job["expired"],
        attempts=job["attempts"],
        replay_safe=supports_idempotent_delivery(job["backend"]),
    ):
        return outcome
    if env.get("MAIL_BACKEND") != job["backend"] or not configured():
        return "pending"
    return deliver_feedback(job, local=local)


def drain(key=None):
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
        state, delay = delivery_outcome(send(job), job["attempts"])
        retry = delay is not None
        with engine.begin() as conn:
            conn.execute(
                text("""
               UPDATE feedback_outbox SET state=:state,
                 due_at=CASE WHEN :retry THEN now()+:seconds * interval '1 second' END,
                 payload=CASE WHEN :retry THEN payload END,
                 recipient=CASE WHEN :retry THEN recipient END
               WHERE submission=:key AND audience=:audience AND attempts=:attempts AND state='sending'
            """),
                dict(
                    state=state,
                    retry=retry,
                    seconds=delay,
                    key=job["submission"],
                    audience=job["audience"],
                    attempts=job["attempts"],
                ),
            )
        if state in ("unknown", "failed"):
            log.error("feedback_delivery audience=%s state=%s", job["audience"], state)
