"""Bounded maintenance tasks. No text, email or object keys in reports."""

import argparse
import json
import time
from contextlib import contextmanager
from typing import TypedDict

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import text

from data.audio.lifecycle import flush_retired
from data.database.runtime import engine
from data.jobs import audio as worker
from data.jobs import recaps
from data.projections import project
from domain.policies.sessions import IDLE_SECONDS

EXPIRY = {
    "rate_limits": "resets_at <= now()",
    "otp_challenges": "expires_at < now() - interval '24 hours'",
    "sessions": f"expires_at <= now() OR revoked_at IS NOT NULL OR last_seen_at <= now()-interval '{IDLE_SECONDS} seconds'",
    "invites": "least(expires_at,finished_at)<now()-interval '7 days'",
    "personal_invites": "least(expires_at,finished_at)<now()-interval '7 days'",
    "audit_log": "occurred_at < now()-interval '90 days'",
    "jobs": "status in ('succeeded','cancelled') and updated_at < now()-interval '24 hours'",
}
OBSOLETE = "status='obsolete' and obsolete_at<now()-interval '72 hours'"


EXPIRED_DRAFT = (
    "status IN ('draft','collecting','preparing','ready') AND ends_at<=now()"
)


class DraftCounts(TypedDict):
    drafts: int
    undated_drafts: int
    oldest_undated_days: int
    fortunes: int
    proposals: int
    text_bytes: int
    proposal_bytes: int
    undated_text_bytes: int


class DraftReport(DraftCounts):
    recordings: int
    measured_audio_bytes: int
    missing: int
    unavailable: int


def measure_drafts() -> DraftReport:
    """On-demand measurement. Never fetch MP3 bodies or keep a DB lock during S3 calls."""
    with engine.connect() as conn:
        conn.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        counts = project(
            DraftCounts,
            conn.execute(
                text(f"""
            WITH candidates AS (
              SELECT id,created_at,ends_at IS NULL AS undated
              FROM events WHERE ({EXPIRED_DRAFT}) OR (status='draft' AND ends_at IS NULL)
            ), entries AS (
              SELECT event_id,false AS proposal,display_text,spoken_text FROM fortunes
              UNION ALL
              SELECT event_id,true,display_text,spoken_text FROM fortune_proposals
            ), sizes AS (
              SELECT undated,proposal,octet_length(display_text)+coalesce(octet_length(spoken_text),0) AS bytes
              FROM candidates JOIN entries ON id=event_id
            )
            SELECT (SELECT count(*) FROM candidates WHERE NOT undated) AS drafts,
              (SELECT count(*) FROM candidates WHERE undated) AS undated_drafts,
              (SELECT coalesce(extract(day FROM now()-min(created_at)),0)::int FROM candidates WHERE undated) AS oldest_undated_days,
              count(*) FILTER(WHERE NOT undated AND NOT proposal) AS fortunes,
              count(*) FILTER(WHERE NOT undated AND proposal) AS proposals,
              coalesce(sum(bytes) FILTER(WHERE NOT undated AND NOT proposal),0) AS text_bytes,
              coalesce(sum(bytes) FILTER(WHERE NOT undated AND proposal),0) AS proposal_bytes,
              coalesce(sum(bytes) FILTER(WHERE undated),0) AS undated_text_bytes
            FROM sizes""")
            )
            .mappings()
            .one(),
        )
        keys = conn.scalars(
            text(f"""
            SELECT a.object_key FROM audio_assets a
            JOIN (SELECT id FROM events WHERE {EXPIRED_DRAFT}) e ON e.id=a.event_id
            WHERE a.object_key IS NOT NULL""")
        ).all()
    stats = DraftReport(
        **counts, recordings=len(keys), measured_audio_bytes=0, missing=0, unavailable=0
    )
    for key in keys:
        try:
            stats["measured_audio_bytes"] += worker.store.size(key)
        except FileNotFoundError:
            stats["missing"] += 1
        except (BotoCoreError, ClientError, OSError):
            stats["unavailable"] += 1
    return stats


class RetentionReport(TypedDict):
    rate_limits: int
    otp_challenges: int
    sessions: int
    invites: int
    personal_invites: int
    audit_log: int
    jobs: int
    audio_assets: int
    events: int
    retired_objects: int
    expired_unpublished: int


def report() -> RetentionReport:
    # All identifiers and conditions come from the fixed retention policy.
    fields = [
        f"(SELECT count(*) FROM {table} WHERE {condition}) AS {table}"
        for table, condition in {
            **EXPIRY,
            "audio_assets": OBSOLETE,
            "events": "status='closed' and purge_after<=now()",
            "retired_objects": "true",
        }.items()
    ]
    fields.append(
        f"(SELECT count(*) FROM events WHERE {EXPIRED_DRAFT}) AS expired_unpublished"
    )
    with engine.connect() as conn:
        counts = conn.execute(text("SELECT " + ", ".join(fields))).mappings().one()
        return project(RetentionReport, counts)


def prune():
    with engine.begin() as conn:
        for table, condition in EXPIRY.items():
            conn.execute(
                text(
                    f"delete from {table} where ctid in (select ctid from {table} where {condition} limit 5000 for update skip locked)"
                )
            )
        conn.execute(
            text("""
            DELETE FROM recap_outbox WHERE created_at<now()-interval '48 hours' AND due_at IS NULL
        """)
        )
        # Deleting an asset queues the object key in the same transaction.
        conn.execute(
            text(f"""DELETE FROM audio_assets WHERE id IN (SELECT id FROM audio_assets
            WHERE {OBSOLETE} LIMIT 100 FOR UPDATE SKIP LOCKED)""")
        )
    flush_retired(strict=True)


@contextmanager
def lease(task):
    with engine.begin() as conn:
        token = conn.scalar(
            text("""insert into worker_leases values(:t,gen_random_uuid(),now()+interval '5 minutes')
        on conflict(task) do update set token=excluded.token,expires_at=excluded.expires_at
        where worker_leases.expires_at<=now() returning token"""),
            dict(t=task),
        )
    try:
        yield bool(token)
    finally:
        if token:
            with engine.begin() as conn:
                conn.execute(
                    text("delete from worker_leases where task=:t and token=:v"),
                    dict(t=task, v=token),
                )


def drain(seconds=110, max_jobs=200):
    with lease("audio") as acquired:
        if not acquired:
            return 0
        processed = 0
        deadline = time.monotonic() + seconds
        while processed < max_jobs and time.monotonic() < deadline and worker.once():
            processed += 1
        return processed


def scan(*, resume_only=False):
    with lease("storage-scan") as acquired:
        if acquired:
            worker.cleanup(resume_only=resume_only)


def queue_metrics() -> worker.QueueMetrics:
    return worker.queue_metrics()


def _record(name, result):
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO maintenance_runs(task,completed_at,summary)
                VALUES(:name,now(),cast(:data AS jsonb))
                ON CONFLICT(task) DO UPDATE SET completed_at=now(),summary=excluded.summary"""),
            dict(name=name, data=json.dumps(result)),
        )


def audio_tick():
    """Called by the authorized scheduler, independent of any open client."""
    with lease("audio-tick") as acquired:
        failed: list[str] = []
        result = dict(busy=not acquired, failed=failed, processed=0, deleted=0)

        def attempt(name, fn):
            try:
                value = fn()
                if name in result:
                    result[name] = value
            except Exception as exc:
                failed.append(name)
                worker.log("maintenance_failure", task=name, code=type(exc).__name__)

        if acquired:
            attempt("deleted", worker.expire_recordings)
        # Reuse the scheduler's snapshot on an idle tick. Avoid claiming a
        # lease and opening another transaction solely to find an empty queue.
        remaining = queue_metrics()
        if acquired and (remaining["due"] or remaining["scan_pending"]):
            if remaining["due"]:
                attempt("processed", lambda: drain(seconds=70, max_jobs=100))
            if remaining["scan_pending"]:
                attempt("storage-scan", lambda: scan(resume_only=True))
            remaining = queue_metrics()
        result["remaining"] = remaining
        if acquired and not remaining["due"]:
            attempt("catalog", worker.prepare_catalog)
        if remaining["oldest_deletion_seconds"] > 86400:
            failed.append("deletion_overdue")
        if remaining["overdue_seconds"] > 900:
            failed.append("synthesis_overdue")
        if acquired:
            _record("audio-tick", result)
        return result


def daily():
    with lease("daily") as acquired:
        if not acquired:
            return {"busy": True}
        failed = []
        for name, fn in [
            ("retention", prune),
            ("purge", worker.purge),
            ("cleanup", scan),
            ("voices", worker.sync_voices),
            ("samples", lambda: worker.samples(scheduled=True)),
            ("audio", lambda: drain(30)),
        ]:
            try:
                fn()
            except Exception as exc:
                failed.append(name)
                worker.log("maintenance_failure", task=name, code=type(exc).__name__)
        result = dict(failed=failed, remaining=report())
        _record("daily", result)
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--measure-drafts",
        action="store_true",
        help="Count expired unpublished events, text and MP3 bytes without deleting anything.",
    )
    args = parser.parse_args()
    print(json.dumps(measure_drafts() if args.measure_drafts else report()))


def expire_audio():
    with lease("expire-recordings") as acquired:
        if not acquired:
            return {"busy": True}
        try:
            deleted = worker.expire_recordings()
        finally:
            # Storage cleanup may fail after the database has closed the event.
            recaps.drain(seconds=20)
        return {"deleted": deleted, "remaining": queue_metrics()}


def tick():
    """Always give all durable queues a turn, even if one provider fails."""
    from data.jobs import feedback

    try:
        result = audio_tick()
    except Exception as exc:
        worker.log("maintenance_failure", task="audio", code=type(exc).__name__)
        result = {"failed": ["audio"]}
    for name, run in (("feedback", feedback.drain), ("recaps", recaps.drain)):
        try:
            run()
        except Exception as exc:
            worker.log("maintenance_failure", task=name, code=type(exc).__name__)
            result.setdefault("failed", []).append(name)
    return result
