"""GlasLab FastAPI worker. Launch with python -m audio_worker run."""

import argparse
import json
import os
import random
import re
import subprocess
import time
import unicodedata
from datetime import UTC, datetime, timedelta

import httpx
from imageio_ffmpeg import get_ffmpeg_exe
from sqlalchemy import text
from sqlalchemy.orm import Session

import audio_store as store
from audio import MODEL_REVISION, fingerprint, invalidate, ready, sample_key, versions
from core import engine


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


def synthesize(row):
    if row["model_revision"] != MODEL_REVISION:
        raise Failure("model_mismatch", True)
    return fetch_mp3(
        "/v1/speech",
        {
            "text": unicodedata.normalize("NFC", row["spoken_text"]),
            "voice": row["voice_id"],
            "speed": float(row["speed"]),
            "format": "mp3",
        },
    )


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
 AND e.status IN ('preparing','ready','scheduled','open','closed')
 AND coalesce(e.purge_after,e.ends_at+interval '2160 hours','infinity')>clock_timestamp()"""


def claim(db):
    job = (
        db.execute(
            text(f"""
        select j.id,j.asset_id,a.event_id,a.fortune_id,j.attempts,j.max_attempts,a.fingerprint
        from jobs j join audio_assets a on a.id=j.asset_id
        join events e on e.id=a.event_id join groups g on g.id=e.group_id
        where {WORKABLE} and a.status='pending' and ((j.status='queued' and j.run_after<=now())
            or (j.status='running' and j.lease_until<=now()))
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
            text("""select e.voice_id,1.00 AS speed,1.00 AS melody,e.model_revision,coalesce(f.spoken_text,f.display_text) AS spoken_text,f.content_version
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
        or current.fingerprint != fingerprint(current)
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


def once(*, background=False):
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
        data, ms = synthesize(job)
        store.put(key, data)
    except Failure as exc:
        error = exc
    except Exception as exc:  # noqa: BLE001 - worker boundary must redact private errors
        error = Failure(type(exc).__name__)
    with Session(engine) as db, db.begin():
        saved = finish(db, job, key, ms, error)
    if not saved and not error:
        store.delete(key)
    log(
        "synthesis",
        saved=saved,
        seconds=round(time.monotonic() - start, 3),
        error=error.code if error else None,
    )
    if not background and error and error.code == "glaslab_429":
        time.sleep(error.delay)
    return not (background and error and error.code == "glaslab_429")


def purge():
    # Keep object references until every delete succeeds. Interrupted runs can repeat safely.
    with engine.begin() as conn:
        conn.execute(
            text("""
            update events set status='closed',closed_at=ends_at,version=version+1,
            purge_after=ends_at+interval '2160 hours'
            where status in ('scheduled','open') and ends_at<=clock_timestamp()
        """)
        )
        expired = conn.scalars(
            text("""
            select id from events where status='closed' and purge_after<=clock_timestamp()
            order by purge_after limit 100
        """)
        ).all()
    removed = failed = 0
    for event_id in expired:
        params = {"e": event_id}
        with engine.begin() as conn:
            if not conn.scalar(
                text("""select id from events where id=:e and status='closed'
                and purge_after<=clock_timestamp() for update skip locked"""),
                params,
            ):
                continue
            invalidate(conn, event_id)
            keys = conn.scalars(
                text("""select object_key from audio_assets where event_id=:e
                    and object_key is not null"""),
                params,
            ).all()
        try:
            for key in keys:
                store.delete(key)
        except Exception as error:  # noqa: BLE001 - storage errors may include private URLs
            failed += 1
            log("purge_error", code=type(error).__name__)
            continue
        with engine.begin() as conn:
            removed += conn.execute(
                text("""delete from events where id=:e and status='closed'
                and purge_after<=clock_timestamp()"""),
                params,
            ).rowcount
    log("purge", removed=removed, failed=failed)
    if failed:
        raise RuntimeError("Incomplete purge. Check storage and retry.")


def cleanup():
    cutoff = datetime.now(UTC) - timedelta(hours=24)
    for key, modified in store.objects():
        if modified >= cutoff or not re.fullmatch(
            r"(?:[a-f0-9-]{73}\.mp3|upload-[\w-]+)", key
        ):
            continue
        with Session(engine) as db:
            if db.scalar(
                text("select 1 from audio_assets where object_key=:k"), {"k": key}
            ):
                continue
        store.delete(key)


def metrics():
    with Session(engine) as db:
        row = (
            db.execute(
                text("""select count(*) queued,coalesce(extract(epoch from now()-min(created_at)),0)::int oldest_seconds
                              from jobs where status='queued'""")
            )
            .mappings()
            .one()
        )
        log("queue", **row)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=["sync", "samples", "run", "once", "cleanup", "metrics", "purge"],
    )
    command = parser.parse_args().command
    if command != "run":
        return {
            "sync": sync_voices,
            "samples": samples,
            "once": once,
            "cleanup": cleanup,
            "purge": purge,
            "metrics": metrics,
        }[command]()
    while True:
        try:
            if not once():
                time.sleep(2)
        except Exception as exc:  # noqa: BLE001 - worker boundary must redact private errors
            log("worker_error", code=type(exc).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
