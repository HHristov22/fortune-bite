"""Bounded maintenance tasks. No text, email or object keys in reports."""

import argparse
import json
import time
from contextlib import contextmanager

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import text

import audio_worker as worker
from core import engine

EXPIRY = {
    "rate_limits": "resets_at <= now()",
    "otp_challenges": "expires_at < now() - interval '24 hours'",
    "sessions": "expires_at < now() OR revoked_at IS NOT NULL OR last_seen_at < now()-interval '168 hours'",
    "invites": "least(expires_at,finished_at)<now()-interval '7 days'",
    "personal_invites": "least(expires_at,finished_at)<now()-interval '7 days'",
    "audit_log": "occurred_at < now()-interval '90 days'",
    "jobs": "status in ('succeeded','cancelled') and updated_at < now()-interval '24 hours'",
}
OBSOLETE = "status='obsolete' and obsolete_at<now()-interval '72 hours'"


EXPIRED_DRAFT = (
    "status IN ('draft','collecting','preparing','ready') AND ends_at<=now()"
)


def measure_drafts():
    """On-demand measurement. Never fetch MP3 bodies or keep a DB lock during S3 calls."""
    with engine.connect() as conn:
        conn.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        stats = dict(
            conn.execute(
                text(f"""
            WITH expired AS (SELECT id FROM events WHERE {EXPIRED_DRAFT})
            SELECT (SELECT count(*) FROM expired) AS drafts, count(*) AS fortunes,
                coalesce(sum(octet_length(display_text)+coalesce(octet_length(spoken_text),0)),0) AS text_bytes
            FROM fortunes JOIN expired ON expired.id=event_id""")
            )
            .mappings()
            .one()
        )
        keys = conn.scalars(
            text(f"""
            SELECT a.object_key FROM audio_assets a
            JOIN (SELECT id FROM events WHERE {EXPIRED_DRAFT}) e ON e.id=a.event_id
            WHERE a.object_key IS NOT NULL""")
        ).all()
    stats.update(recordings=len(keys), measured_audio_bytes=0, missing=0, unavailable=0)
    for key in keys:
        try:
            stats["measured_audio_bytes"] += worker.store.size(key)
        except FileNotFoundError:
            stats["missing"] += 1
        except (BotoCoreError, ClientError, OSError):
            stats["unavailable"] += 1
    return stats


def report():
    with engine.connect() as conn:
        counts = {
            name: conn.scalar(text(f"select count(*) from {name} where {where}"))
            for name, where in {
                **EXPIRY,
                "audio_assets": OBSOLETE,
                "events": "status='closed' and purge_after<=now()",
                "retired_objects": "true",
            }.items()
        }
        counts["expired_unpublished"] = conn.scalar(
            text(f"select count(*) from events where {EXPIRED_DRAFT}")
        )
        return counts


def prune():
    with engine.begin() as conn:
        for table, condition in EXPIRY.items():
            conn.execute(
                text(
                    f"delete from {table} where ctid in (select ctid from {table} where {condition} limit 5000 for update skip locked)"
                )
            )
        # Retire the version and queue its unique key atomically. Re-preparation
        # can now create only a new asset and a fresh object key.
        conn.execute(
            text(f"""with retired as (
          delete from audio_assets where id in (select id from audio_assets where {OBSOLETE}
          limit 100 for update skip locked) returning object_key)
          insert into retired_objects(object_key) select object_key from retired where object_key is not null
          on conflict do nothing""")
        )
        keys = conn.scalars(
            text("""select object_key from retired_objects r
          where not exists(select from audio_assets a where a.object_key=r.object_key)
          order by queued_at limit 100""")
        ).all()
    for key in keys:
        worker.store.delete(key)
        with engine.begin() as conn:
            conn.execute(
                text("delete from retired_objects where object_key=:key"), dict(key=key)
            )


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


def drain(seconds=110):
    with lease("audio") as acquired:
        if not acquired:
            return
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and worker.once(background=True):
            pass


def daily():
    with lease("daily") as acquired:
        if not acquired:
            return {"busy": True}
        failed = []
        for name, fn in [
            ("retention", prune),
            ("purge", worker.purge),
            ("cleanup", worker.cleanup),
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
        with engine.begin() as conn:
            conn.execute(
                text("""insert into maintenance_runs values('daily',now(),cast(:data as jsonb))
             on conflict(task) do update set completed_at=now(),summary=excluded.summary"""),
                dict(data=json.dumps(result)),
            )
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--measure-drafts",
        action="store_true",
        help="Count expired unpublished events, text and MP3 bytes without deleting anything.",
    )
    args = parser.parse_args()
    print(json.dumps(measure_drafts() if args.measure_drafts else report()))
