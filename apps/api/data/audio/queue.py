"""Shared recording identity, availability and queue transitions under event locks."""

import os
from collections.abc import Callable, Sequence
from typing import TypedDict
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import Connection, event, text
from sqlalchemy.orm import Session

from data.audio import formats
from data.audio import storage as store
from data.audio.jobs import CatalogReading
from data.projections import optional_scalar, project_many, scalar
from domain.entities.recordings import AssetStatus, RecordingIdentity, RecordingVersion
from domain.policies.recordings import (
    require_capacity,
    require_supported_models,
)

STORAGE_ERRORS = (OSError, BotoCoreError, ClientError, RuntimeError, KeyError)


def fingerprint(row: RecordingIdentity) -> str:
    return formats.registry.for_revision(row["model_revision"]).fingerprint(row)


def versions(
    db: Session | Connection, e: UUID, fortune_id: UUID | None = None
) -> list[RecordingVersion]:
    result = db.execute(
        text(
            """
      select f.event_id,f.id fortune_id,f.author_id,f.builtin_id,coalesce(f.spoken_text,f.display_text) AS spoken_text,f.content_version,
             e.voice_id,e.model_revision,1.00 AS speed,1.00 AS melody,
             a.fingerprint,a.status,a.object_key,a.id asset_id,j.last_error_code
      from events e join fortunes f on e.id=f.event_id
      left join audio_assets a on a.event_id=e.id and a.fortune_id=f.id and a.status<>'obsolete'
      left join jobs j on j.asset_id=a.id where e.id=:e
    """
            + (" and f.id=:f" if fortune_id else "")
        ),
        {"e": e, "f": fortune_id},
    ).mappings()
    return project_many(RecordingVersion, result)


def locally_present(key: str | None) -> bool:
    if not key:
        return False
    # Outside development the database is authoritative. Never call S3 under a row lock.
    if os.getenv("STORAGE_BACKEND") != "local":
        return True
    try:
        return 0 < store.size(key) <= store.MAX_BYTES
    except STORAGE_ERRORS:
        return False


def ready(db: Session | Connection, e: UUID) -> bool:
    target = optional_scalar(
        int, db.scalar(text("select target_count from events where id=:e"), {"e": e})
    )
    rows = versions(db, e)
    return len(rows) == target and all(
        r["status"] == "ready"
        and formats.matches_fingerprint(r)
        and locally_present(r["object_key"])
        for r in rows
    )


def after_queue_commit(db: Session, notify: Callable[[], None]) -> None:
    """Subscribe for this session only, without coupling queue operations to HTTP."""

    @event.listens_for(db, "after_commit")
    def committed(session: Session) -> None:
        if session.info.pop("audio_queued", False):
            notify()

    @event.listens_for(db, "after_rollback")
    def rolled_back(session: Session) -> None:
        session.info.pop("audio_queued", None)


def mark_queued(db: Session | Connection) -> None:
    # Connection.info survives pool returns. Only request sessions need a wakeup.
    if isinstance(db, Session):
        db.info["audio_queued"] = True


def reset(db: Session | Connection, asset: UUID) -> None:
    reset_many(db, [asset])


def reset_many(db: Session | Connection, assets: list[UUID]) -> None:
    if not assets:
        return
    queued = db.scalar(
        text("""
        WITH pending AS (
          UPDATE audio_assets SET status='pending',object_key=null,duration_ms=null
          WHERE id=ANY(:ids) RETURNING id
        )
        INSERT INTO jobs(asset_id) SELECT id FROM pending
        ON CONFLICT(asset_id) DO UPDATE SET status='queued',attempts=0,run_after=now(),
            lease_token=null,lease_until=null,last_error_code=null,updated_at=now()
        RETURNING true
        """),
        {"ids": assets},
    )
    if optional_scalar(bool, queued):
        mark_queued(db)


def invalidate(db: Session | Connection, e: UUID) -> None:
    db.execute(
        text("""
      with old as (update audio_assets set status='obsolete' where event_id=:e and status<>'obsolete' returning id)
      update jobs set status='cancelled',lease_token=null,lease_until=null,updated_at=now()
      where asset_id in (select id from old) and status in ('queued','running')
    """),
        {"e": e},
    )


def check_capacity(
    db: Session | Connection, e: UUID, count: int, *, replacing: bool
) -> None:
    # Caller already holds the event lock. No network calls under this lock.
    group = scalar(
        UUID, db.scalar(text("select group_id from events where id=:e"), {"e": e})
    )
    db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:k,0))"),
        {"k": "audio:" + str(group)},
    )
    pending = scalar(
        int,
        db.scalar(
            text("""select count(*) from audio_assets a join events e on e.id=a.event_id
            where e.group_id=:g and (not :replacing or e.id<>:e) and a.status='pending'"""),
            {"g": group, "e": e, "replacing": replacing},
        ),
    )
    require_capacity(pending, count)


class _ActivatedAsset(TypedDict):
    id: UUID
    status: AssetStatus
    object_key: str | None


class _LinkedRecording(TypedDict):
    asset_id: UUID
    fortune_id: UUID
    builtin_id: UUID
    object_key: str
    duration_ms: int


def _attach_catalog(
    db: Session | Connection, rows: Sequence[RecordingVersion], pending: list[UUID]
) -> list[UUID]:
    """Bind verified shared files without sending ready pieces through synthesis."""
    builtins = {r["fortune_id"]: r for r in rows if r["builtin_id"] is not None}
    if not pending or not builtins:
        return pending
    links = db.execute(
        text("""
            SELECT a.id AS asset_id,f.id AS fortune_id,f.builtin_id,r.object_key,r.duration_ms
            FROM audio_assets a JOIN fortunes f ON f.event_id=a.event_id AND f.id=a.fortune_id
            JOIN events e ON e.id=f.event_id
            JOIN builtin_recordings r ON r.builtin_id=f.builtin_id AND r.voice_id=e.voice_id
            WHERE a.id=ANY(:ids) AND r.status='ready'
        """),
        {"ids": pending},
    )
    verified: dict[UUID, tuple[str, int]] = {}
    for link in project_many(_LinkedRecording, links.mappings()):
        row = builtins[link["fortune_id"]]
        reading = CatalogReading(
            builtin_id=link["builtin_id"],
            spoken_text=row["spoken_text"],
            voice_id=row["voice_id"],
            model_revision=row["model_revision"],
            speed=row["speed"],
            melody=row["melody"],
        )
        key = link["object_key"]
        # The event may hold an earlier text or model revision than the live catalog.
        adapter = formats.registry.for_job(reading)
        if adapter.catalog_key(reading) != key or not locally_present(key):
            continue
        asset = link["asset_id"]
        verified[asset] = (store.catalog_reference(key, asset), link["duration_ms"])
    if verified:
        db.execute(
            text("""
            UPDATE audio_assets SET status='ready',object_key=r.key,duration_ms=r.ms
            FROM unnest(cast(:ids AS uuid[]),cast(:keys AS text[]),cast(:durations AS int[]))
                AS r(asset,key,ms) WHERE id=r.asset
            """),
            {
                "ids": list(verified),
                "keys": [item[0] for item in verified.values()],
                "durations": [item[1] for item in verified.values()],
            },
        )
    return [asset for asset in pending if asset not in verified]


def _activate(
    db: Session | Connection,
    e: UUID,
    rows: Sequence[RecordingVersion],
    *,
    replacing: bool,
) -> list[UUID]:
    """Reuse matching obsolete recordings and restore jobs for all pending assets."""
    require_supported_models(
        (row["model_revision"] for row in rows), formats.registry.revisions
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
            "ids": [r["fortune_id"] for r in rows],
            "fps": [fingerprint(r) for r in rows],
        },
    )
    pending = [
        asset["id"]
        for asset in project_many(_ActivatedAsset, assets.mappings())
        if asset["status"] != "ready" or not locally_present(asset["object_key"])
    ]
    pending = _attach_catalog(db, rows, pending)
    reset_many(db, pending)
    return pending


def enqueue_new(
    db: Session | Connection, e: UUID, fortune_id: UUID | None = None
) -> None:
    """Append under the event lock, preserving active leases and recordings."""
    rows = [r for r in versions(db, e, fortune_id) if r["asset_id"] is None]
    if rows:
        _activate(db, e, rows, replacing=False)


def enqueue(db: Session | Connection, e: UUID) -> bool:
    pending = _activate(db, e, versions(db, e), replacing=True)
    return not pending and ready(db, e)


def sample_key(voice: str) -> str:
    return formats.registry.sample_key(voice)
