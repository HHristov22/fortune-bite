"""Authenticated feedback, with one atomic enqueue and two independent deliveries."""

import hmac
import json
import logging
import secrets
import smtplib
import time
from email.utils import parseaddr
from typing import Literal
from uuid import UUID

import httpx
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text

import mail_delivery
from core import DB, User, configured, consume_limit, digest, engine, env, fail, local
from feedback_mail import confirmation, owner_notice
from inputs import Input

router = APIRouter()
log = logging.getLogger("uvicorn.error")


def oversized(request: Request) -> bool:
    """Reject unbounded feedback before FastAPI reads or parses the body."""
    if request.method != "POST" or request.url.path.rstrip("/") != "/api/v1/feedback":
        return False
    size = request.headers.get("content-length", "")
    return (
        not size.isdecimal()
        or len(size) > 5
        or int(size) > 16384
        or "transfer-encoding" in request.headers
    )


class FeedbackInput(Input):
    request_id: UUID
    kind: Literal["opinion", "idea", "problem"]
    message: str = Field(default="", max_length=800)
    rating: int | None = Field(default=None, strict=True, ge=1, le=5)
    area: (
        Literal["login", "table", "invite", "add", "draw", "voice", "profile", "other"]
        | None
    ) = Field(
        default=None, description="Required for problems. Omit for opinions and ideas."
    )

    @model_validator(mode="after")
    def check_fields(self):
        if self.kind != "opinion" and "rating" in self.model_fields_set:
            raise ValueError("Unexpected rating")
        if self.kind == "problem" and self.area is None:
            raise ValueError("Missing problem area")
        if self.kind != "problem" and "area" in self.model_fields_set:
            raise ValueError("Unexpected area")
        if not self.message and self.rating is None:
            raise ValueError("Empty feedback")
        return self


class Receipt(BaseModel):
    reference: str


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


@router.post("/feedback", status_code=202)
def submit(
    data: FeedbackInput, user: User, db: DB, background: BackgroundTasks
) -> Receipt:
    if not user["email"] or not user["email_verified"]:
        fail(403, "email_unverified", "Потвърди имейла си, за да изпратиш отзива.")
    key = digest(f"feedback:{user['id']}:{data.request_id}")
    payload = data.model_dump(exclude={"request_id"}, exclude_none=True)
    fingerprint = hmac.digest(
        env["INVITE_PEPPER"].encode(),
        json.dumps(payload, sort_keys=True).encode(),
        "sha256",
    )
    # Serialize retries even before the first transaction becomes visible.
    db.execute(
        text("SELECT pg_advisory_xact_lock(:lock)"),
        {"lock": int.from_bytes(key[:8], signed=True)},
    )
    previous = db.execute(
        text(
            "SELECT fingerprint,reference FROM feedback_outbox WHERE submission=:key AND audience='owner'"
        ),
        {"key": key},
    ).first()
    if previous:
        if previous.fingerprint != fingerprint:
            fail(
                409, "feedback_conflict", "Отзивът вече е изпратен с друго съдържание."
            )
        return Receipt(reference=previous.reference)
    owner = owner_address()
    if not owner or (
        env.get("APP_ENV") == "preview"
        and not {owner, user["email"]}.issubset(
            env.get("PREVIEW_RECIPIENTS", "").split(",")
        )
    ):
        fail(
            503,
            "mail_unavailable",
            "В момента не можем да приемем отзива. Опитай отново по-късно.",
        )
    consume_limit(db, "feedback:" + str(user["id"]), 5, 600)
    ref = "FB-" + secrets.token_hex(6).upper()
    db.execute(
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
            for audience, email, content in [
                ("owner", owner, payload),
                ("sender", user["email"], {"kind": data.kind}),
            ]
        ],
    )
    # get_db commits at function scope. The scheduled drain also runs if this
    # best-effort wakeup never happens (client disconnect or function restart).
    background.add_task(drain, key)
    return Receipt(reference=ref)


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
    # SMTP has no delivery lookup or idempotent replay. Never blindly resend
    # after a lost final response or a crash between sending and recording it.
    if job["previous"] == "sending" and job["backend"] != "resend":
        return "unknown"
    if job["expired"] or job["attempts"] > 5:
        return "failed"
    if env.get("MAIL_BACKEND") != job["backend"] or not configured():
        return "pending"
    ref = job["reference"]
    payload = job["payload"]
    letter = (
        owner_notice(payload, ref, job["created_at"])
        if job["audience"] == "owner"
        else confirmation(ref, payload.get("kind"))
    )
    try:
        mail_delivery.deliver(
            job["recipient"],
            letter,
            local=local,
            delivery_key=f"{ref}-{job['audience']}",
        )
    except mail_delivery.DeliveryUnknown:
        return "unknown"
    except smtplib.SMTPRecipientsRefused as exc:
        return (
            "pending"
            if all(400 <= v[0] < 500 for v in exc.recipients.values())
            else "failed"
        )
    except smtplib.SMTPResponseException as exc:
        return "pending" if 400 <= exc.smtp_code < 500 else "failed"
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        return "pending" if code in (408, 409, 429) or code >= 500 else "failed"
    except (OSError, httpx.TransportError):
        return "pending"
    except Exception:
        return "failed"
    return "sent"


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
        state = send(job)
        if state == "pending" and job["attempts"] >= 5:
            state = "failed"
        retry = state == "pending"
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
                    seconds=60 * 4 ** (job["attempts"] - 1),
                    key=job["submission"],
                    audience=job["audience"],
                    attempts=job["attempts"],
                ),
            )
        if state in ("unknown", "failed"):
            log.error("feedback_delivery audience=%s state=%s", job["audience"], state)


if __name__ == "__main__":
    drain()
