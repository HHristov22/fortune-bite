"""Recording jobs and storage maintenance. Launch with python -m audio_worker run."""

import argparse
import json
import re
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import TypedDict

from botocore.exceptions import ClientError
from sqlalchemy import text
from sqlalchemy.orm import Session

from data.audio import formats
from data.audio import storage as store
from data.audio.jobs import CatalogReading, SynthesisRequest
from data.audio.lifecycle import expire_recordings, flush_retired
from data.database.runtime import engine
from data.jobs import recaps
from data.projections import project, project_many
from data.repositories.builtin_recordings import claim_link, defer_link, link_verified
from data.repositories.recordings import (
    WORKABLE,
    claim,
    finish,
    pause_provider,
    provider_delay,
)
from domain.policies.recordings import RecordingFailure


def log(action, **fields):
    print(json.dumps({"action": action, **fields}), flush=True)


@contextmanager
def provider_request(adapter: formats.RecordingFormat, *, queued: bool = False):
    """Check immediately before I/O, after any cache hit. Release the DB first."""
    with engine.connect() as conn:
        delay = provider_delay(conn, adapter.BACKOFF_KEY)
    if delay > 0:
        raise RecordingFailure("provider_paused", delay=delay)
    try:
        yield
    except RecordingFailure as exc:
        # Leased jobs persist this in finish(), together with the retry.
        if exc.shared_backoff and not queued:
            with engine.begin() as conn:
                pause_provider(conn, adapter.BACKOFF_KEY, exc.delay)
        raise


def _catalog_key(row: SynthesisRequest, adapter: formats.RecordingFormat) -> str:
    key = adapter.catalog_key(row)
    if (
        not store.CATALOG.fullmatch(key)
        or not key.endswith(adapter.EXTENSION)
        or store.media_key(key) != key
    ):
        raise RecordingFailure("invalid_catalog_key", permanent=True)
    return key


def catalog_key(row: SynthesisRequest) -> str:
    return _catalog_key(row, formats.registry.for_job(row))


def cached_duration(key, adapter: formats.RecordingFormat):
    try:
        if data := store.read_bounded(key):
            return adapter.validate_audio(data)[1]
    except (FileNotFoundError, RecordingFailure):
        pass
    return None


def catalog_recording(row: SynthesisRequest) -> tuple[str, int, bool]:
    """Only built-ins may be retained across events. Never hold a DB lock during I/O."""
    adapter = formats.registry.for_job(row)
    key = _catalog_key(row, adapter)
    if ms := cached_duration(key, adapter):
        return key, ms, False
    # Separate workers can encounter the same missing voice at different tables.
    with engine.begin() as conn:
        token = conn.scalar(
            text("""INSERT INTO worker_leases(task,token,expires_at)
            VALUES(:key,gen_random_uuid(),now()+interval '120 seconds')
            ON CONFLICT(task) DO UPDATE SET token=excluded.token,expires_at=excluded.expires_at
            WHERE worker_leases.expires_at<=now() RETURNING token"""),
            dict(key=key),
        )
    if not token:
        raise RecordingFailure("catalog_busy", delay=5)
    try:
        if ms := cached_duration(key, adapter):
            return key, ms, False
        with provider_request(adapter, queued="asset_id" in row):
            data, ms = adapter.synthesize(row)
        store.put(key, data)
        return key, ms, True
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM worker_leases WHERE task=:key AND token=:token"),
                dict(key=key, token=token),
            )


def prepare_catalog(*, limit=4, seconds=18):
    """Bounded background refresh for direct SQL changes, including unused voices."""
    deadline = time.monotonic() + seconds
    processed = 0
    for _ in range(limit):
        if time.monotonic() >= deadline:
            break
        with engine.begin() as conn:
            row = claim_link(conn)
        if not row:
            break
        try:
            if row["check_only"]:
                key = catalog_key(row)
                duration = cached_duration(key, formats.registry.current)
                if not duration:
                    raise RecordingFailure("missing_audio", permanent=True)
                created = False
            else:
                key, duration, created = catalog_recording(row)
            with engine.begin() as conn:
                link_verified(conn, row, key, duration)
            if created:
                time.sleep(3.2)
        except Exception as exc:  # Persist only a provider code or exception class.
            error = (
                exc
                if isinstance(exc, RecordingFailure)
                else RecordingFailure(type(exc).__name__)
            )
            with engine.begin() as conn:
                defer_link(conn, row, error)
            log("catalog_error", code=error.code, voice=row["voice_id"])
        processed += 1
    return processed


def prewarm(limit, voices=None):
    if not 1 <= limit <= 20:
        raise ValueError("Expected 1–20 catalog entries")
    with engine.connect() as conn:
        records = conn.execute(
            text("""
            SELECT b.id AS builtin_id,b.spoken_text,v.id AS voice_id,
                1.00 AS speed,1.00 AS melody,:revision AS model_revision
            FROM (SELECT id,coalesce(spoken_text,display_text) AS spoken_text FROM builtin_fortunes WHERE active ORDER BY id LIMIT :limit) b
            JOIN builtin_recordings r ON r.builtin_id=b.id
            JOIN voices v ON v.id=r.voice_id WHERE v.active
            AND (:all_voices OR v.id = ANY(CAST(:voices AS text[])))
            ORDER BY b.id,v.id
        """),
            dict(
                limit=limit,
                revision=formats.registry.current.MODEL_REVISION,
                all_voices=voices is None,
                voices=voices or [],
            ),
        ).mappings()
        rows = project_many(CatalogReading, records)
    if not rows:
        raise RecordingFailure("empty_catalog")
    generated = 0
    for row in rows:
        key, ms, created = catalog_recording(row)
        with engine.begin() as conn:
            link_verified(conn, row, key, ms)
        log("catalog_audio", voice=row["voice_id"], ms=ms, created=created)
        if created:
            generated += 1
            time.sleep(3.2)
    result = dict(generated=generated, reused=len(rows) - generated)
    log("prewarm", **result)
    return result


def sync_voices():
    adapter = formats.registry.current
    with provider_request(adapter):
        voices = adapter.fetch_voices()
    with engine.begin() as conn:
        conn.execute(
            text("update voices set active=false where active and not(id=any(:ids))"),
            dict(ids=list(voices)),
        )
        conn.execute(
            text("""insert into voices(id,label,last_seen_at) values(:id,:label,now())
            on conflict(id) do update set label=excluded.label,active=true,last_seen_at=now()"""),
            [dict(id=k, label=v) for k, v in voices.items()],
        )
    return len(voices)


def samples(*, scheduled=False):
    with Session(engine) as db:
        voices = db.scalars(
            text("select id from voices where active order by id")
        ).all()
    adapter = formats.registry.current
    for voice in voices:
        start = time.monotonic()
        key = formats.registry.sample_key(voice)
        with provider_request(adapter):
            data, ms = adapter.sample_audio(voice, scheduled=scheduled)
        store.put(key, data)
        log("sample", voice=voice, ms=ms, seconds=round(time.monotonic() - start, 3))


def once():
    with Session(engine) as db, db.begin():
        job = claim(db)
    if not job:
        return False
    start = time.monotonic()
    key = error = ms = None
    try:
        if job["attempts"] >= job["max_attempts"]:
            raise RecordingFailure("lease_expired", True)
        if job["builtin_id"]:
            shared, ms, _ = catalog_recording(job)
            key = store.catalog_reference(shared, job["asset_id"])
        else:
            adapter = formats.registry.for_job(job)
            key = f"{job['asset_id']}-{job['token']}{adapter.EXTENSION}"
            with provider_request(adapter, queued=True):
                data, ms = adapter.synthesize(job)
            store.put(key, data)
    except RecordingFailure as exc:
        error = exc
    except Exception as exc:  # noqa: BLE001 - worker boundary must redact private errors
        error = RecordingFailure(type(exc).__name__)
    with Session(engine) as db, db.begin():
        saved = finish(db, job, key, ms, error)
        if job["builtin_id"] and not error and key and ms:
            link_verified(db.connection(), job, store.media_key(key), ms)
        if not saved and not error:
            # The occasion may have closed while GlasLab was rendering.
            db.execute(
                text(
                    "INSERT INTO retired_objects(object_key) VALUES(:key) ON CONFLICT DO NOTHING"
                ),
                {"key": key},
            )
    if not saved and not error:
        flush_retired()
    log(
        "synthesis",
        saved=saved,
        seconds=round(time.monotonic() - start, 3),
        error=error.code if error else None,
    )
    # The next claim observes any recorded backoff. Never block a worker
    # sleeping through an entire Retry-After, including in local mode.
    return True


def purge():
    expire_recordings()
    with engine.begin() as conn:
        removed = conn.execute(
            text("""
            DELETE FROM events WHERE id IN (
              SELECT id FROM events WHERE status='closed' AND purge_after<=clock_timestamp()
              ORDER BY purge_after LIMIT 100 FOR UPDATE SKIP LOCKED
            )
            """)
        ).rowcount
    log("purge", removed=removed)


def cleanup(*, seconds=15, batch=500, max_pages=20, resume_only=False):
    """Persist each page and its orphan candidates atomically, never logging keys."""
    deadline = time.monotonic() + seconds
    with engine.connect() as conn:
        cursor = conn.scalar(
            text("SELECT scan_cursor FROM maintenance_runs WHERE task='storage-scan'")
        )
    if resume_only and not cursor:
        return
    cutoff = datetime.now(UTC) - timedelta(hours=24)
    scanned = queued = 0
    for _ in range(max_pages):
        if time.monotonic() >= deadline:
            break
        try:
            entries, cursor = store.object_page(cursor, batch)
        except ClientError as exc:
            if not cursor or exc.response["Error"]["Code"] not in {
                "InvalidToken",
                "InvalidArgument",
            }:
                raise
            # A provider may invalidate a continuation token between invocations.
            entries, cursor = store.object_page(None, batch)
        scanned += len(entries)
        keys = [
            key
            for key, modified in entries
            if modified < cutoff
            and (
                re.fullmatch(r"upload-[\w-]+", key)
                or (
                    key.endswith(formats.registry.extensions)
                    and re.fullmatch(r"[a-f0-9-]{73}\.[a-z0-9]+", key)
                )
            )
        ]
        with engine.begin() as conn:
            if keys:
                queued += conn.execute(
                    text("""
                    INSERT INTO retired_objects(object_key)
                    SELECT candidate FROM unnest(cast(:keys as text[])) AS f(candidate)
                    WHERE NOT EXISTS (SELECT FROM audio_assets WHERE object_key=candidate)
                    ON CONFLICT DO NOTHING
                """),
                    dict(keys=keys),
                ).rowcount
            conn.execute(
                text("""
                INSERT INTO maintenance_runs(task,completed_at,summary,scan_cursor)
                VALUES ('storage-scan',now(),cast(:stats AS jsonb),:cursor)
                ON CONFLICT(task) DO UPDATE SET completed_at=now(),
                    summary=excluded.summary,scan_cursor=excluded.scan_cursor
                """),
                dict(
                    stats=json.dumps(
                        dict(scanned=scanned, queued=queued, more=bool(cursor))
                    ),
                    cursor=cursor,
                ),
            )
        if not cursor:
            break
    if queued:
        flush_retired(strict=True, seconds=max(0, deadline - time.monotonic()))
    log("storage_scan", scanned=scanned, queued=queued, more=bool(cursor))


class QueueMetrics(TypedDict):
    queued: int
    failed_jobs: int
    running: int
    oldest_seconds: int
    due: int
    overdue_seconds: int
    mean_ready_seconds: float
    inbox_connections: int
    retired_objects: int
    deletion_retries: int
    oldest_deletion_seconds: int
    backoff_seconds: int
    scan_pending: bool


def queue_metrics() -> QueueMetrics:
    with engine.connect() as conn:
        return project(
            QueueMetrics,
            conn.execute(
                text(f"""
            WITH active AS (
                SELECT j.status,j.run_after,j.lease_until,j.created_at,j.updated_at,e.model_revision FROM jobs j
                JOIN audio_assets a ON a.id=j.asset_id
                JOIN events e ON e.id=a.event_id JOIN groups g ON g.id=e.group_id
                WHERE {WORKABLE} AND a.status<>'obsolete'
            ), deadlines AS (
                SELECT CASE WHEN status='queued' THEN run_after ELSE lease_until END AS due_at,
                    EXISTS (SELECT FROM worker_leases
                            WHERE task=(CAST(:backoffs AS jsonb)->>active.model_revision)
                              AND expires_at>now()) AS paused
                FROM active WHERE status IN ('queued','running')
            )
            SELECT count(*) FILTER(WHERE status='queued') AS queued,
              count(*) FILTER(WHERE status='failed') AS failed_jobs,
              count(*) FILTER(WHERE status='running') AS running,
              coalesce(extract(epoch FROM now()-(min(created_at) FILTER(WHERE status='queued'))),0)::int AS oldest_seconds,
              (SELECT count(*) FROM deadlines WHERE due_at<=now()) AS due,
              (SELECT greatest(0,extract(epoch FROM now()-min(due_at)))::int FROM deadlines WHERE NOT paused) AS overdue_seconds,
              coalesce(round(avg(extract(epoch FROM updated_at-created_at)) FILTER(WHERE status='succeeded'),2),0)::float AS mean_ready_seconds,
              (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()
                AND application_name='fortunebite-inbox') AS inbox_connections,
              (SELECT count(*) FROM retired_objects) AS retired_objects,
              (SELECT count(*) FROM retired_objects WHERE attempts>0) AS deletion_retries,
              (SELECT greatest(0,extract(epoch FROM now()-min(queued_at)))::int FROM retired_objects) AS oldest_deletion_seconds,
              (SELECT greatest(0,extract(epoch FROM max(expires_at)-now()))::int FROM worker_leases
                WHERE task IN (SELECT value FROM jsonb_each_text(CAST(:backoffs AS jsonb)))) AS backoff_seconds,
              EXISTS(SELECT FROM maintenance_runs WHERE task='storage-scan' AND scan_cursor IS NOT NULL) AS scan_pending
            FROM active
        """),
                {"backoffs": json.dumps(formats.registry.backoffs)},
            )
            .mappings()
            .one(),
        )


def metrics():
    log("queue", **queue_metrics())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=[
            "sync",
            "samples",
            "run",
            "once",
            "cleanup",
            "metrics",
            "purge",
            "prewarm",
        ],
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Prewarm the first N catalog fortunes with selected voices (default: both catalog voices)",
    )
    parser.add_argument(
        "--voice",
        action="append",
        help="Prewarm only this voice ID. Repeat to select more voices.",
    )
    args = parser.parse_args()
    command = args.command
    if command == "prewarm":
        if args.limit is None or not 1 <= args.limit <= 20:
            parser.error("prewarm requires --limit 1–20")
        try:
            return prewarm(args.limit, args.voice)
        except Exception as exc:
            log(
                "prewarm_failed",
                code=exc.code
                if isinstance(exc, RecordingFailure)
                else type(exc).__name__,
                retry_after=getattr(exc, "delay", 0),
            )
            raise SystemExit(1) from None
    if args.limit is not None or args.voice:
        parser.error("--limit and --voice only apply to prewarm")
    if command != "run":
        return {
            "sync": sync_voices,
            "samples": samples,
            "once": once,
            "cleanup": cleanup,
            "purge": purge,
            "metrics": metrics,
        }[command]()
    next_cleanup = 0.0
    while True:
        try:
            if time.monotonic() >= next_cleanup:
                next_cleanup = time.monotonic() + 30
                expire_recordings()
                recaps.drain()
            if not once() and not prepare_catalog(limit=1):
                time.sleep(2)
        except Exception as exc:  # noqa: BLE001 - worker boundary must redact private errors
            log("worker_error", code=type(exc).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
