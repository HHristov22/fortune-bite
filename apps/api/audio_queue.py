"""Shared recording identity, availability and queue transitions under event locks."""

import os
from collections.abc import Callable

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import event, text
from sqlalchemy.orm import Session

import audio_store as store
from audio_identity import MODEL_REVISION, PROFILE
from audio_identity import fingerprint as raw_fingerprint
from core import fail
from speech_text import prepare_speech

STORAGE_ERRORS = (OSError, BotoCoreError, ClientError, RuntimeError, KeyError)


def fingerprint(row):
    """Key new jobs by the exact reading submitted to the speech service."""
    return raw_fingerprint({**row, "spoken_text": prepare_speech(row["spoken_text"])})


def matches_fingerprint(row):
    # Existing v1 audio and pending jobs predate automatic reading preparation.
    return row.fingerprint == fingerprint(row) or row.fingerprint == raw_fingerprint(
        row
    )


def versions(db, e, fortune_id=None):
    return (
        db.execute(
            text(
                """
      select f.event_id,f.id fortune_id,f.author_id,coalesce(f.spoken_text,f.display_text) AS spoken_text,f.content_version,
             e.voice_id,e.model_revision,1.00 AS speed,1.00 AS melody,
             a.fingerprint,a.status,a.object_key,a.id asset_id,j.last_error_code
      from events e join fortunes f on e.id=f.event_id
      left join audio_assets a on a.event_id=e.id and a.fortune_id=f.id and a.status<>'obsolete'
      left join jobs j on j.asset_id=a.id where e.id=:e
    """
                + (" and f.id=:f" if fortune_id else "")
            ),
            {"e": e, "f": fortune_id},
        )
        .mappings()
        .all()
    )


def locally_present(key):
    # Outside development the database is authoritative. Never call S3 under a row lock.
    if os.getenv("STORAGE_BACKEND") != "local":
        return True
    try:
        return 0 < store.size(key) <= store.MAX_BYTES
    except STORAGE_ERRORS:
        return False


def ready(db, e):
    target = db.scalar(text("select target_count from events where id=:e"), {"e": e})
    rows = versions(db, e)
    return len(rows) == target and all(
        r.status == "ready" and matches_fingerprint(r) and locally_present(r.object_key)
        for r in rows
    )


def after_queue_commit(db: Session, notify: Callable[[], None]):
    """Subscribe for this session only, without coupling queue operations to HTTP."""

    @event.listens_for(db, "after_commit")
    def committed(session):
        if session.info.pop("audio_queued", False):
            notify()

    @event.listens_for(db, "after_rollback")
    def rolled_back(session):
        session.info.pop("audio_queued", None)


def mark_queued(db):
    # Connection.info survives pool returns. Only request sessions need a wakeup.
    if isinstance(db, Session):
        db.info["audio_queued"] = True


def reset(db, asset):
    reset_many(db, [asset])


def reset_many(db, assets):
    if not assets:
        return
    result = db.execute(
        text("""
        WITH pending AS (
          UPDATE audio_assets SET status='pending',object_key=null,duration_ms=null
          WHERE id=ANY(:ids) RETURNING id
        )
        INSERT INTO jobs(asset_id) SELECT id FROM pending
        ON CONFLICT(asset_id) DO UPDATE SET status='queued',attempts=0,run_after=now(),
            lease_token=null,lease_until=null,last_error_code=null,updated_at=now()
        """),
        {"ids": assets},
    )
    if result.rowcount > 0:
        mark_queued(db)


def invalidate(db, e):
    db.execute(
        text("""
      with old as (update audio_assets set status='obsolete' where event_id=:e and status<>'obsolete' returning id)
      update jobs set status='cancelled',lease_token=null,lease_until=null,updated_at=now()
      where asset_id in (select id from old) and status in ('queued','running')
    """),
        {"e": e},
    )


def check_capacity(db, e, count, *, replacing):
    # Caller already holds the event lock. No network calls under this lock.
    group = db.scalar(text("select group_id from events where id=:e"), {"e": e})
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": "audio:" + str(group)},
    )
    pending = db.scalar(
        text("""select count(*) from audio_assets a join events e on e.id=a.event_id
            where e.group_id=:g and (not :replacing or e.id<>:e) and a.status='pending'"""),
        {"g": group, "e": e, "replacing": replacing},
    )
    if pending + count > 1000:
        fail(
            429,
            "queue_full",
            "Все още озвучаваме други късмети. Опитай пак след малко.",
        )


def _activate(db, e, rows, *, replacing):
    """Reuse matching obsolete recordings and restore jobs for all pending assets."""
    if any(row.model_revision != MODEL_REVISION for row in rows):
        fail(
            409,
            "model_version",
            "Не можем да направим нови записи за тази баница с избрания глас.",
        )
    check_capacity(db, e, len(rows), replacing=replacing)
    if replacing:
        invalidate(db, e)
    assets = db.execute(
        text("""
        INSERT INTO audio_assets(event_id,fortune_id,fingerprint)
        SELECT :e, f.id, f.fp FROM unnest(cast(:ids as uuid[]),cast(:fps as text[])) AS f(id,fp)
        ON CONFLICT(event_id,fortune_id,fingerprint) DO UPDATE SET
          status=CASE WHEN audio_assets.object_key IS NOT NULL THEN 'ready' ELSE 'pending' END
        WHERE audio_assets.status='obsolete'
        RETURNING id,status,object_key
        """),
        {
            "e": e,
            "ids": [r.fortune_id for r in rows],
            "fps": [fingerprint(r) for r in rows],
        },
    )
    pending = [
        asset.id
        for asset in assets
        if asset.status != "ready" or not locally_present(asset.object_key)
    ]
    reset_many(db, pending)
    return pending


def enqueue_new(db, e, fortune_id=None):
    """Append under the event lock, preserving active leases and recordings."""
    rows = [r for r in versions(db, e, fortune_id) if r.asset_id is None]
    if rows:
        _activate(db, e, rows, replacing=False)


def enqueue(db, e):
    pending = _activate(db, e, versions(db, e), replacing=True)
    return not pending and ready(db, e)


def sample_key(voice):
    return f"sample-{MODEL_REVISION}-{PROFILE}-{voice}.mp3"
