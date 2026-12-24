"""Private CPU worker. Launch with python -m audio_worker run."""

import argparse
import io
import json
import os
import random
import re
import subprocess
import time
import unicodedata
import wave
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

import audio_store as store
from audio import MODEL_REVISION, fingerprint, invalidate, ready, sample_key, versions
from core import engine

SAMPLE = "Честит празник! Очакват те здраве и много поводи за усмивка."
MAX_WAV = 24000 * 2 * 180 + 4096


def log(action, **fields):
    print(json.dumps({"action": action, **fields}), flush=True)


def encode(data):
    with wave.open(io.BytesIO(data), "rb") as wav:
        frames = wav.getnframes()
        if (
            wav.getnchannels(),
            wav.getframerate(),
            wav.getsampwidth(),
            wav.getcomptype(),
        ) != (1, 24000, 2, "NONE") or not 240 <= frames <= 24000 * 180:
            raise ValueError("Invalid PCM format")
        pcm = wav.readframes(frames)
        if len(pcm) != frames * 2 or not any(pcm):
            raise ValueError("Invalid PCM data")
    mp3 = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "s16le",
            "-ar",
            "24000",
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-vn",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "96k",
            "-f",
            "mp3",
            "pipe:1",
        ],
        input=pcm,
        capture_output=True,
        check=True,
        timeout=20,
    ).stdout
    if len(mp3) < 100 or not mp3.startswith((b"ID3", b"\xff")):
        raise ValueError("Invalid MP3")
    return mp3, round(frames / 24)


class Failure(Exception):
    def __init__(self, code, permanent=False, delay=0):
        self.code = code
        self.permanent = permanent
        self.delay = delay
        super().__init__(code)


def synthesize(row):
    if row["model_revision"] != MODEL_REVISION:
        raise Failure("model_mismatch", True)
    payload = {
        "text": unicodedata.normalize("NFC", row["spoken_text"]),
        "voice": row["voice_id"],
        "speed": float(row["speed"]),
        "melody": float(row["melody"]),
    }
    with httpx.stream(
        "POST",
        os.environ["TTS_BASE_URL"].rstrip("/") + "/v1/tts",
        json=payload,
        headers={"X-API-Key": os.environ["TTS_API_KEY"]},
        timeout=httpx.Timeout(60, connect=3),
        trust_env=False,
    ) as response:
        if response.status_code != 200:
            retry = response.headers.get("retry-after", "")
            raise Failure(
                f"tts_{response.status_code}",
                response.status_code in (401, 403, 422),
                min(int(retry), 3600) if retry.isdecimal() and len(retry) < 8 else 0,
            )
        if response.headers.get("x-model-revision") != MODEL_REVISION:
            raise Failure("model_mismatch", True)
        if response.headers.get("content-type") != "audio/wav":
            raise Failure("invalid_audio")
        data = bytearray()
        for block in response.iter_bytes(65536):
            data.extend(block)
            if len(data) > MAX_WAV:
                raise Failure("oversize")
    return encode(data)


def sample_audio(row):
    # The model accepts a single synthesis at once, including while creating samples.
    for pause in (2, 8, 30, None):
        try:
            return synthesize(row)
        except (Failure, httpx.TransportError) as error:
            if pause is None or (isinstance(error, Failure) and error.permanent):
                raise
            time.sleep(max(pause, getattr(error, "delay", 0)))


def samples():
    with Session(engine) as db:
        voices = db.scalars(
            text("select id from voices where active order by id")
        ).all()
    for voice in voices:
        start = time.monotonic()
        mp3, ms = sample_audio(
            {
                "model_revision": MODEL_REVISION,
                "voice_id": voice,
                "speed": 1,
                "melody": 1,
                "spoken_text": SAMPLE,
            }
        )
        store.put(sample_key(voice), mp3)
        log("sample", voice=voice, ms=ms, seconds=round(time.monotonic() - start, 3))


def claim(db):
    job = (
        db.execute(
            text("""
        select j.id,j.asset_id,a.event_id,a.fortune_id,j.attempts,j.max_attempts,a.fingerprint
        from jobs j join audio_assets a on a.id=j.asset_id
        where a.status='pending' and ((j.status='queued' and j.run_after<=now())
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
            text("""select e.voice_id,e.speed,e.melody,e.model_revision,f.spoken_text,f.content_version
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
        text("select status,audio_mode from events where id=:event_id for update"), job
    ).first()
    if (
        not event
        or event.audio_mode != "required"
        or event.status not in ("preparing", "ready", "open", "scheduled", "closed")
    ):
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
    return True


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
        "command", choices=["samples", "run", "once", "cleanup", "metrics", "purge"]
    )
    command = parser.parse_args().command
    if command != "run":
        return {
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
