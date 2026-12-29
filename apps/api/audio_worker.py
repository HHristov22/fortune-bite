"""GlasLab FastAPI worker. Launch with python -m audio_worker run."""

import argparse
import hashlib
import json
import os
import random
import re
import subprocess
import time
import unicodedata
from datetime import UTC, datetime, timedelta

import httpx
from botocore.exceptions import ClientError
from imageio_ffmpeg import get_ffmpeg_exe
from sqlalchemy import text
from sqlalchemy.orm import Session

import audio_store as store
from audio_identity import MODEL_REVISION, PROFILE
from audio_identity import fingerprint as raw_fingerprint
from audio_lifecycle import expire_recordings, flush_retired
from audio_queue import (
    matches_fingerprint,
    ready,
    sample_key,
    versions,
)
from core import engine
from speech_text import prepare_speech


def log(action, **fields):
    print(json.dumps({"action": action, **fields}), flush=True)


class Failure(Exception):
    def __init__(self, code, permanent=False, delay=0):
        self.code = code
        self.permanent = permanent
        self.delay = delay
        super().__init__(code)


def validate_mp3(data):
    # Decode a bounded stream to verify duration and reject empty audio.
    result = subprocess.run(
        [
            get_ffmpeg_exe(),
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-f",
            "mp3",
            "-i",
            "pipe:0",
            "-t",
            "181",
            "-ar",
            "24000",
            "-ac",
            "1",
            "-f",
            "s16le",
            "pipe:1",
        ],
        input=data,
        capture_output=True,
        timeout=15,
    )
    pcm = result.stdout
    if result.returncode or not 480 <= len(pcm) <= 180 * 48000 or not any(pcm):
        raise Failure("invalid_audio")
    return bytes(data), round(len(pcm) / 48)


def glaslab_url():
    base = os.getenv(
        "GLASLAB_URL", "https://glaslab-840583036406.europe-west1.run.app"
    ).rstrip("/")
    return base


def fetch_mp3(path, payload=None):
    base = glaslab_url()
    with httpx.stream(
        "GET" if payload is None else "POST",
        base + path,
        json=payload,
        timeout=httpx.Timeout(85, connect=5),
        trust_env=False,
    ) as response:
        if response.status_code != 200:
            status = response.status_code
            retry = response.headers.get("retry-after", "")
            delay = min(int(retry), 3600) if retry.isdecimal() and len(retry) < 8 else 0
            raise Failure(
                f"glaslab_{status}",
                400 <= status < 500 and status not in (408, 425, 429),
                delay or (60 if status == 429 else 0),
            )
        if response.headers.get("content-type", "").split(";")[0] != "audio/mpeg":
            raise Failure("invalid_audio")
        data = bytearray()
        for block in response.iter_bytes(65536):
            data.extend(block)
            if len(data) > store.MAX_BYTES:
                raise Failure("oversize", True)
    return validate_mp3(data)


def reading(row):
    if row.get("fingerprint") and row["fingerprint"] == raw_fingerprint(row):
        # A retry of an older asset must render the original reading.
        return unicodedata.normalize("NFC", row["spoken_text"])
    return prepare_speech(row["spoken_text"])


def synthesize(row):
    if row["model_revision"] != MODEL_REVISION:
        raise Failure("model_mismatch", True)
    return fetch_mp3(
        "/v1/speech",
        {
            "text": reading(row),
            "voice": row["voice_id"],
            "speed": float(row["speed"]),
            "format": "mp3",
        },
    )


def catalog_key(row):
    identity = [
        "catalog-v1",
        str(row["builtin_id"]),
        row["spoken_text"],
        reading(row),
        row["voice_id"],
        row["model_revision"],
        PROFILE,
        format(row["speed"], ".2f"),
        format(row["melody"], ".2f"),
    ]
    digest = hashlib.sha256(json.dumps(identity, separators=(",", ":")).encode())
    return f"catalog-{digest.hexdigest()}.mp3"


def cached_duration(key):
    try:
        size = store.size(key)
        if 0 < size <= store.MAX_BYTES:
            return validate_mp3(store.read(key, 0, size - 1))[1]
    except (FileNotFoundError, Failure):
        pass
    return None


def catalog_recording(row):
    """Only built-ins may be retained across events. Never hold a DB lock during I/O."""
    key = catalog_key(row)
    if ms := cached_duration(key):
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
        raise Failure("catalog_busy", delay=5)
    try:
        if ms := cached_duration(key):
            return key, ms, False
        data, ms = synthesize(row)
        store.put(key, data)
        return key, ms, True
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM worker_leases WHERE task=:key AND token=:token"),
                dict(key=key, token=token),
            )


def prewarm(limit, voices=None):
    if not 1 <= limit <= 20:
        raise ValueError("Expected 1–20 catalog entries")
    with engine.connect() as conn:
        rows = (
            conn.execute(
                text("""
            SELECT b.id AS builtin_id,b.spoken_text,v.id AS voice_id,
                1.00 AS speed,1.00 AS melody,:revision AS model_revision
            FROM (SELECT id,coalesce(spoken_text,display_text) AS spoken_text FROM builtin_fortunes WHERE active ORDER BY id LIMIT :limit) b
            CROSS JOIN voices v WHERE v.active
            AND (:all_voices OR v.id = ANY(CAST(:voices AS text[])))
            ORDER BY b.id,v.id
        """),
                dict(
                    limit=limit,
                    revision=MODEL_REVISION,
                    all_voices=voices is None,
                    voices=voices or [],
                ),
            )
            .mappings()
            .all()
        )
    if not rows:
        raise Failure("empty_catalog")
    generated = 0
    for row in rows:
        _, ms, created = catalog_recording(row)
        log("catalog_audio", voice=row["voice_id"], ms=ms, created=created)
        if created:
            generated += 1
            time.sleep(3.2)
    result = dict(generated=generated, reused=len(rows) - generated)
    log("prewarm", **result)
    return result


def sample_audio(voice):
    for pause in (2, 8, 30, None):
        try:
            return fetch_mp3(f"/v1/voices/{voice}/sample")
        except (Failure, httpx.TransportError) as error:
            if pause is None or (isinstance(error, Failure) and error.permanent):
                raise
            time.sleep(max(pause, getattr(error, "delay", 0)))


def sync_voices():
    response = httpx.get(glaslab_url() + "/v1/voices", timeout=20, trust_env=False)
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise Failure("invalid_catalog")
    voices = {}
    for item in rows:
        voice = item["id"]
        label = item["name"].strip()
        if (
            item.get("language") != "bg"
            or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", voice)
            or not 1 <= len(label) <= 60
            or voice in voices
        ):
            raise Failure("invalid_catalog")
        voices[voice] = label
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
    for voice in voices:
        start = time.monotonic()
        mp3, ms = (
            fetch_mp3(f"/v1/voices/{voice}/sample")
            if scheduled
            else sample_audio(voice)
        )
        store.put(sample_key(voice), mp3)
        log("sample", voice=voice, ms=ms, seconds=round(time.monotonic() - start, 3))


WORKABLE = """g.archived_at IS NULL AND e.audio_mode='required'
 AND e.status IN ('preparing','ready','scheduled','open')
 AND (e.ends_at IS NULL OR e.ends_at>clock_timestamp())"""


def claim(db):
    job = (
        db.execute(
            text(f"""
        select j.id,j.asset_id,a.event_id,a.fortune_id,j.attempts,j.max_attempts,a.fingerprint
        from jobs j join audio_assets a on a.id=j.asset_id
        join events e on e.id=a.event_id join groups g on g.id=e.group_id
        where {WORKABLE} and a.status='pending' and ((j.status='queued' and j.run_after<=now())
            or (j.status='running' and j.lease_until<=now()))
        and not exists (select from worker_leases where task='glaslab-backoff' and expires_at>now())
        order by j.run_after,j.id limit 1 for update of j skip locked
    """)
        )
        .mappings()
        .first()
    )
    if not job:
        return None
    token = db.scalar(
        text("""
        update jobs set attempts=least(attempts+1,max_attempts),status='running',lease_token=gen_random_uuid(),
        lease_until=clock_timestamp()+interval '120 seconds',updated_at=now() where id=:id returning lease_token
    """),
        {"id": job.id},
    )
    data = (
        db.execute(
            text("""select f.builtin_id,e.voice_id,1.00 AS speed,1.00 AS melody,e.model_revision,coalesce(f.spoken_text,f.display_text) AS spoken_text,f.content_version
        from events e join fortunes f on e.id=f.event_id where e.id=:e and f.id=:f"""),
            {"e": job.event_id, "f": job.fortune_id},
        )
        .mappings()
        .one()
    )
    return dict(job, **data, token=token)


def finish(db, job, key=None, ms=None, error=None):
    e = job["event_id"]
    event = db.execute(
        text(f"""select e.id,e.status from events e join groups g on g.id=e.group_id
        where e.id=:event_id and {WORKABLE} for update of e for share of g"""),
        job,
    ).first()
    if not event:
        return False
    asset = db.scalar(
        text(
            "select id from audio_assets where id=:asset_id and status='pending' for update"
        ),
        job,
    )
    if not asset or not db.scalar(
        text("""select id from jobs where id=:id and status='running' and
        lease_token=:token and lease_until>clock_timestamp() for update"""),
        job,
    ):
        return False
    current = next(
        (r for r in versions(db, e, job["fortune_id"]) if r.asset_id == asset), None
    )
    if (
        not current
        or not matches_fingerprint(current)
        or current.fingerprint != job["fingerprint"]
    ):
        db.execute(
            text("update audio_assets set status='obsolete' where id=:asset_id"), job
        )
        db.execute(
            text(
                "update jobs set status='cancelled',lease_token=null,lease_until=null,updated_at=now() where id=:id"
            ),
            job,
        )
        return False
    if error:
        if error.code == "catalog_busy":
            db.execute(
                text("""UPDATE jobs SET status='queued',attempts=attempts-1,
                      run_after=now()+interval '5 seconds',lease_token=null,
                      lease_until=null,updated_at=now() WHERE id=:id"""),
                job,
            )
            return False
        failed = error.permanent or job["attempts"] + 1 >= job["max_attempts"]
        delay = max(error.delay, [2, 8, 30][min(2, job["attempts"])] + random.random())
        db.execute(
            text("""update jobs set status=:state,run_after=now()+:delay*interval '1 second',
            last_error_code=:code,lease_token=null,lease_until=null,updated_at=now() where id=:id"""),
            dict(
                job,
                state="failed" if failed else "queued",
                delay=delay,
                code=error.code,
            ),
        )
        if error.code == "glaslab_429":
            # Other instances and later ticks must respect the same Retry-After.
            db.execute(
                text("""
              INSERT INTO worker_leases(task,token,expires_at)
              VALUES ('glaslab-backoff',gen_random_uuid(),now()+:delay*interval '1 second')
              ON CONFLICT(task) DO UPDATE SET expires_at=greatest(worker_leases.expires_at,excluded.expires_at)
            """),
                dict(delay=delay),
            )
        if failed:
            db.execute(
                text("update audio_assets set status='failed' where id=:asset_id"), job
            )
        return False
    db.execute(
        text("""update audio_assets set status='ready',object_key=:key,duration_ms=:ms
        where id=:asset_id"""),
        dict(job, key=key, ms=ms),
    )
    db.execute(
        text("""update jobs set status='succeeded',lease_token=null,lease_until=null,
        last_error_code=null,updated_at=now() where id=:id"""),
        job,
    )
    if event.status == "preparing" and ready(db, e):
        db.execute(
            text(
                "update events set status='ready',version=version+1 where id=:event_id"
            ),
            job,
        )
    return True


def once():
    with Session(engine) as db, db.begin():
        job = claim(db)
    if not job:
        return False
    start = time.monotonic()
    key = f"{job['asset_id']}-{job['token']}.mp3"
    error = ms = None
    try:
        if job["attempts"] >= job["max_attempts"]:
            raise Failure("lease_expired", True)
        if job["builtin_id"]:
            shared, ms, _ = catalog_recording(job)
            key = store.catalog_reference(shared, job["asset_id"])
        else:
            data, ms = synthesize(job)
            store.put(key, data)
    except Failure as exc:
        error = exc
    except Exception as exc:  # noqa: BLE001 - worker boundary must redact private errors
        error = Failure(type(exc).__name__)
    with Session(engine) as db, db.begin():
        saved = finish(db, job, key, ms, error)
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
            and re.fullmatch(r"(?:[a-f0-9-]{73}\.mp3|upload-[\w-]+)", key)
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


def queue_metrics():
    with engine.connect() as conn:
        return dict(
            conn.execute(
                text(f"""
            WITH active AS (
                SELECT j.status,j.run_after,j.lease_until,j.created_at,j.updated_at FROM jobs j
                JOIN audio_assets a ON a.id=j.asset_id
                JOIN events e ON e.id=a.event_id JOIN groups g ON g.id=e.group_id
                WHERE {WORKABLE} AND a.status<>'obsolete'
            ), deadlines AS (
                SELECT CASE WHEN status='queued' THEN run_after ELSE lease_until END AS due_at
                FROM active WHERE status IN ('queued','running')
            )
            SELECT count(*) FILTER(WHERE status='queued') AS queued,
              count(*) FILTER(WHERE status='failed') AS failed_jobs,
              count(*) FILTER(WHERE status='running') AS running,
              coalesce(extract(epoch FROM now()-(min(created_at) FILTER(WHERE status='queued'))),0)::int AS oldest_seconds,
              (SELECT count(*) FROM deadlines WHERE due_at<=now()) AS due,
              (SELECT greatest(0,extract(epoch FROM now()-min(due_at)))::int FROM deadlines) AS overdue_seconds,
              coalesce(round(avg(extract(epoch FROM updated_at-created_at)) FILTER(WHERE status='succeeded'),2),0)::float AS mean_ready_seconds,
              (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()
                AND application_name='fortunebite-inbox') AS inbox_connections,
              (SELECT count(*) FROM retired_objects) AS retired_objects,
              (SELECT count(*) FROM retired_objects WHERE attempts>0) AS deletion_retries,
              (SELECT greatest(0,extract(epoch FROM now()-min(queued_at)))::int FROM retired_objects) AS oldest_deletion_seconds,
              (SELECT greatest(0,extract(epoch FROM max(expires_at)-now()))::int FROM worker_leases
                WHERE task='glaslab-backoff') AS backoff_seconds,
              EXISTS(SELECT FROM maintenance_runs WHERE task='storage-scan' AND scan_cursor IS NOT NULL) AS scan_pending
            FROM active
        """)
            )
            .mappings()
            .one()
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
        help="Prewarm the first N catalog fortunes with selected voices (default: all active)",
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
                code=exc.code if isinstance(exc, Failure) else type(exc).__name__,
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
            if not once():
                time.sleep(2)
        except Exception as exc:  # noqa: BLE001 - worker boundary must redact private errors
            log("worker_error", code=type(exc).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
