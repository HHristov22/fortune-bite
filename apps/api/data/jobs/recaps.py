"""Private, bounded delivery of the shared midnight results."""

import logging
import time
from datetime import datetime
from typing import Literal, TypedDict
from uuid import UUID

from sqlalchemy import Connection, text

from config.settings import env, local
from data.database.runtime import configured, engine
from data.mail.delivery import IDEMPOTENT_BACKENDS, deliver_once, outbox_backend
from data.mail.recap import Draw, recap_letter
from data.mail.templates import Letter
from data.projections import project_many, project_optional
from domain.policies.delivery import (
    MAX_AGE_HOURS,
    MAX_ATTEMPTS,
    DeliveryState,
    delivery_outcome,
    prior_outcome,
)

log = logging.getLogger("uvicorn.error")


class _Due(TypedDict):
    delivery_id: UUID
    event_id: UUID
    title: str
    ends_at: datetime
    recipient: str | None
    state: Literal["pending", "sending"]
    attempts: int
    expired: bool
    backend: str | None


def enqueue() -> None:
    # Both automatic closing paths record the original deadline. A manual
    # close has a different timestamp. Consume the marker and fan out atomically.
    with engine.begin() as conn:
        conn.execute(
            text("""
            WITH due AS (
                SELECT id FROM events
                WHERE recap_pending AND status='closed' AND closed_at=ends_at AND ends_at<=now()
                ORDER BY ends_at,id LIMIT 100 FOR UPDATE SKIP LOCKED
            ), finished AS (
                UPDATE events e SET recap_pending=false FROM due WHERE e.id=due.id
                RETURNING e.id,e.group_id,e.ends_at
            )
            INSERT INTO recap_outbox(event_id,group_id,user_id)
            SELECT e.id,e.group_id,m.user_id FROM finished e
            JOIN groups g ON g.id=e.group_id AND g.archived_at IS NULL
            JOIN memberships m ON m.group_id=e.group_id AND m.status='active'
            JOIN users u ON u.id=m.user_id AND u.disabled_at IS NULL
            WHERE coalesce(m.rejoined_at,m.created_at)<e.ends_at
              AND u.email_verified AND u.email IS NOT NULL
            ON CONFLICT(event_id,user_id) DO NOTHING
        """)
        )


def _settle(
    conn: Connection,
    job: _Due,
    state: DeliveryState | Literal["cancelled"],
    delay: int | None = None,
) -> None:
    conn.execute(
        text("""
            UPDATE recap_outbox SET state=:outcome,
                due_at=CASE WHEN :retry THEN now()+:seconds * interval '1 second' END
            WHERE delivery_id=:delivery_id AND state=:previous AND attempts=:attempts
        """),
        dict(
            outcome=state,
            retry=delay is not None,
            seconds=delay,
            delivery_id=job["delivery_id"],
            previous=job["state"],
            attempts=job["attempts"],
        ),
    )
    if state in ("unknown", "failed"):
        log.error("recap_delivery state=%s", state)


def _draws(conn: Connection, event_id: UUID) -> list[Draw]:
    return project_many(
        Draw,
        conn.execute(
            text("""
            SELECT CASE WHEN m.status='active' THEN u.first_name || ' ' || u.last_name END AS name,
                   CASE WHEN m.status='active' THEN u.avatar_id END AS avatar_id,
                   f.display_text
            FROM draws d
            JOIN fortunes f ON f.event_id=d.event_id AND f.id=d.fortune_id
            JOIN users u ON u.id=d.user_id
            JOIN memberships m ON m.group_id=d.group_id AND m.user_id=d.user_id
            WHERE d.event_id=:event AND d.hidden_at IS NULL AND u.disabled_at IS NULL
            ORDER BY d.drawn_at,d.id
            """),
            {"event": event_id},
        ).mappings(),
    )


def _process_one(backend: str | None, letters: dict[UUID, Letter]) -> bool:
    with engine.begin() as conn:
        job = project_optional(
            _Due,
            conn.execute(
                text("""
                SELECT r.delivery_id,r.event_id,r.state,r.attempts,r.backend,e.title,e.ends_at,
                       r.created_at<=now()-:hours * interval '1 hour' AS expired,
                       CASE WHEN m.status='active' AND coalesce(m.rejoined_at,m.created_at)<e.ends_at
                            AND g.archived_at IS NULL AND u.disabled_at IS NULL AND u.email_verified
                            THEN u.email END AS recipient
                FROM recap_outbox r JOIN events e ON e.id=r.event_id
                JOIN groups g ON g.id=r.group_id
                JOIN memberships m ON m.group_id=r.group_id AND m.user_id=r.user_id
                JOIN users u ON u.id=r.user_id
                WHERE r.due_at<=now() AND (
                    coalesce(r.backend,:backend)=:backend OR r.attempts>=:maximum
                    OR r.created_at<=now()-:hours * interval '1 hour'
                    OR (r.state='sending' AND r.backend<>ALL(CAST(:safe AS text[])))
                )
                ORDER BY r.due_at,r.event_id,r.delivery_id LIMIT 1 FOR UPDATE OF r SKIP LOCKED
            """),
                dict(
                    backend=backend,
                    maximum=MAX_ATTEMPTS,
                    hours=MAX_AGE_HOURS,
                    safe=list(IDEMPOTENT_BACKENDS),
                ),
            )
            .mappings()
            .first(),
        )
        if job is None:
            return False
        previous = prior_outcome(
            previous=job["state"],
            attempts=job["attempts"],
            expired=job["expired"],
            replay_safe=job["backend"] in IDEMPOTENT_BACKENDS,
        )
        recipient = job["recipient"]
        if previous or not recipient:
            _settle(conn, job, previous or "cancelled")
            return True

        event_id = job["event_id"]
        draws = None if event_id in letters else _draws(conn, event_id)
        conn.execute(
            text("""
            UPDATE recap_outbox SET state='sending',attempts=attempts+1,backend=:backend,
                due_at=now()+interval '3 minutes' WHERE delivery_id=:id
        """),
            dict(backend=backend, id=job["delivery_id"]),
        )
        job["attempts"] += 1
        job["state"] = "sending"

    # No database connection or event lock during rendering or network I/O.
    if draws is not None:
        letters[event_id] = recap_letter(job["title"], job["ends_at"], draws)
    outcome = deliver_once(
        recipient,
        letters[event_id],
        local=local,
        delivery_key=f"fb-recap-{job['delivery_id'].hex}",
    )
    state, delay = delivery_outcome(outcome, job["attempts"])
    with engine.begin() as conn:
        _settle(conn, job, state, delay)
    return True


def drain(*, seconds: int = 10) -> None:
    enqueue()
    backend = outbox_backend(local=local) if configured() else None
    # Development's opt-in to real signup mail must never enable bulk delivery.
    if (local and backend != "mailpit") or (
        not local and env.get("APP_ENV") != "production"
    ):
        backend = None
    deadline = time.monotonic() + seconds
    # Share one rendered body per occasion within this batch only.
    letters: dict[UUID, Letter] = {}
    for _ in range(50):
        if time.monotonic() >= deadline or not _process_one(backend, letters):
            break
