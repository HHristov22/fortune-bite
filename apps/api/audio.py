"""Event audio orchestration and authenticated byte serving. Synthesis is delegated to GlasLab."""

import os
import re
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

import audio_store as store
from audio_identity import MODEL_REVISION, PROFILE
from audio_identity import fingerprint as raw_fingerprint
from core import DB, User, fail
from speech_text import prepare_speech

router = APIRouter()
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


def reset(db, asset):
    reset_many(db, [asset])


def reset_many(db, assets):
    if not assets:
        return
    db.execute(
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


def enqueue_new(db, e, fortune_id=None):
    """Append audio jobs under the event lock without invalidating existing leases or recordings."""
    rows = [r for r in versions(db, e, fortune_id) if r.asset_id is None]
    if not rows:
        return
    if any(row.model_revision != MODEL_REVISION for row in rows):
        fail(
            409,
            "model_version",
            "Не можем да направим нови записи за тази баница с избрания глас.",
        )
    check_capacity(db, e, len(rows), replacing=False)
    db.execute(
        text("""
        with added as (
            insert into audio_assets(event_id, fortune_id, fingerprint)
            select :e, f.id, f.fp from unnest(cast(:ids as uuid[]),cast(:fps as text[])) as f(id,fp)
            on conflict(event_id, fortune_id, fingerprint) do nothing returning id
        )
        insert into jobs(asset_id) select id from added
    """),
        {
            "e": e,
            "ids": [r.fortune_id for r in rows],
            "fps": [fingerprint(r) for r in rows],
        },
    )


def enqueue(db, e):
    rows = versions(db, e)
    check_capacity(db, e, len(rows), replacing=True)
    if any(row.model_revision != MODEL_REVISION for row in rows):
        fail(
            409,
            "model_version",
            "Не можем да направим нови записи за тази баница с избрания глас.",
        )
    invalidate(db, e)
    assets = db.execute(
        text("""
        INSERT INTO audio_assets(event_id,fortune_id,fingerprint)
        SELECT :e, f.id, f.fp FROM unnest(cast(:ids as uuid[]),cast(:fps as text[])) AS f(id,fp)
        ON CONFLICT(event_id,fortune_id,fingerprint) DO UPDATE SET
          status=CASE WHEN audio_assets.object_key IS NOT NULL THEN 'ready' ELSE 'pending' END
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
    return not pending and ready(db, e)


def sample_key(voice):
    return f"sample-{MODEL_REVISION}-{PROFILE}-{voice}.mp3"


def serve(request, key, missing=None):
    try:
        total = store.size(key)
        if not 0 < total <= store.MAX_BYTES:
            raise FileNotFoundError
        headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        }
        start, end = 0, total - 1
        span = request.headers.get("Range")
        if span is not None:
            match = re.fullmatch(r"bytes=([0-9]{0,15})-([0-9]{0,15})", span)
            if not match or not any(match.groups()):
                return Response(
                    status_code=416, headers={"Content-Range": f"bytes */{total}"}
                )
            left, right = match.groups()
            if left:
                start = int(left)
                if right:
                    end = min(end, int(right))
            else:
                start = max(0, total - int(right))
            if start > end:
                return Response(
                    status_code=416, headers={"Content-Range": f"bytes */{total}"}
                )
            headers["Content-Range"] = f"bytes {start}-{end}/{total}"
        data = store.read(key, start, end)
        if len(data) != end - start + 1:
            raise OSError
        return Response(
            data, 206 if span else 200, headers=headers, media_type="audio/mpeg"
        )
    except FileNotFoundError:
        if missing:
            missing()
    except STORAGE_ERRORS:
        pass
    fail(503, "audio_unavailable", "Записът временно не е достъпен.")


class Voice(BaseModel):
    id: str
    label: str
    sample_url: str | None


@router.get("/voices")
def voices(db: DB, user: User) -> list[Voice]:
    rows = db.execute(
        text("select id,label from voices where active order by id")
    ).all()
    result = []
    try:
        samples = store.samples()
    except STORAGE_ERRORS:
        samples = set()
    for row in rows:
        available = sample_key(row.id) in samples
        result.append(
            Voice(
                id=row.id,
                label=row.label,
                sample_url=f"/api/v1/voices/{row.id}/sample" if available else None,
            )
        )
    return result


@router.get("/voices/{v}/sample", response_class=Response)
def sample(v: str, request: Request, db: DB, user: User):
    if not db.scalar(text("select active from voices where id=:v"), {"v": v}):
        fail(404, "voice_missing", "Този глас вече не е в списъка. Избери друг.")
    return serve(request, sample_key(v))


def audio_member(db, e, user, lock=False):
    row = (
        db.execute(
            text(
                """select e.*,m.role from events e join memberships m on m.group_id=e.group_id
        join groups g on g.id=e.group_id where e.id=:e and m.user_id=:u and m.status='active'
        and g.archived_at is null
        and e.status<>'closed' and (e.ends_at IS NULL OR e.ends_at>clock_timestamp())"""
                + (" for update of e" if lock else "")
            ),
            {"e": e, "u": user["id"]},
        )
        .mappings()
        .first()
    )
    if not row:
        fail(404, "event_missing", "Тази баница не е достъпна.")
    if lock and (
        row.status == "closed"
        or (row.ends_at and row.ends_at <= db.scalar(text("select clock_timestamp()")))
    ):
        fail(409, "invalid_state", "Баницата вече е прибрана.")
    return row


class Item(BaseModel):
    fortune_id: UUID
    status: str
    error_code: str | None
    preview_url: str | None


class Preparation(BaseModel):
    version: int
    status: str
    total: int
    ready: int
    failed: int
    items: list[Item]


@router.get("/events/{e}/preparation")
def preparation(e: UUID, db: DB, user: User) -> Preparation:
    event = audio_member(db, e, user)
    items = []
    for r in versions(db, e):
        status = r.status if matches_fingerprint(r) else "missing"
        url = (
            f"/api/v1/events/{e}/fortunes/{r.fortune_id}/preview"
            if status == "ready"
            and (event.role == "owner" or r.author_id == user["id"])
            else None
        )
        items.append(
            Item(
                fortune_id=r.fortune_id,
                status=status,
                error_code=r.last_error_code,
                preview_url=url,
            )
        )
    return Preparation(
        version=event.version,
        status=event.status,
        total=event.target_count,
        ready=sum(i.status == "ready" for i in items),
        failed=sum(i.status == "failed" for i in items),
        items=items,
    )


class Retry(BaseModel):
    model_config = ConfigDict(extra="forbid")


@router.post("/events/{e}/fortunes/{f}/retry", status_code=202)
def retry(e: UUID, f: UUID, db: DB, user: User, body: Retry):
    event = audio_member(db, e, user, True)
    for r in versions(db, e):
        if (
            event.status in ("preparing", "ready", "scheduled", "open")
            and r.fortune_id == f
            and r.status == "failed"
            and matches_fingerprint(r)
        ):
            reset(db, r.asset_id)
            return {"status": "queued"}
    fail(409, "stale_job", "Състоянието на записа се промени. Обнови страницата.")


def playback(db, e, f, request):
    for row in versions(db, e, f):
        if row.fortune_id == f and row.status == "ready" and matches_fingerprint(row):

            def repair(row=row):
                if not db.scalar(
                    text("""select id from events where id=:e and status<>'closed'
                        and (ends_at is null or ends_at>clock_timestamp()) for update"""),
                    {"e": e},
                ):
                    return
                if db.scalar(
                    text(
                        "select id from audio_assets where id=:a and status='ready' and object_key=:k for update"
                    ),
                    {"a": row.asset_id, "k": row.object_key},
                ):
                    reset(db, row.asset_id)
                    db.execute(
                        text(
                            "update events set status='preparing',version=version+1 where id=:e and status='ready'"
                        ),
                        {"e": e},
                    )
                    db.commit()
                    request.state.repair_audio = True

            if not db.scalar(
                text("""select true from events where id=:e and status<>'closed'
                and (ends_at is null or ends_at>clock_timestamp())"""),
                {"e": e},
            ):
                fail(404, "audio_missing", "Няма такъв запис.")
            return serve(request, row.object_key, repair)
    fail(404, "audio_missing", "Няма готов запис.")


@router.get("/events/{e}/fortunes/{f}/preview", response_class=Response)
def preview(e: UUID, f: UUID, request: Request, db: DB, user: User):
    event = audio_member(db, e, user)
    if event.role != "owner" and not db.scalar(
        text("select true from fortunes where event_id=:e and id=:f and author_id=:u"),
        {"e": e, "f": f, "u": user["id"]},
    ):
        fail(404, "audio_missing", "Няма такъв запис.")
    return playback(db, e, f, request)


@router.get("/events/{e}/me/audio", response_class=Response)
def mine(e: UUID, request: Request, db: DB, user: User, draw_id: UUID | None = None):
    f = db.scalar(
        text("""
        select d.fortune_id from draws d join events e on e.id=d.event_id
        join memberships m on m.group_id=e.group_id and m.user_id=d.user_id
        join groups g on g.id=e.group_id
        where d.event_id=:e and d.hidden_at is null and d.user_id=:u and m.status='active' and g.archived_at is null
          and (cast(:draw_id as uuid) is null or d.id=:draw_id)
          and e.audio_mode='required' and e.status in ('open','scheduled') and e.ends_at>clock_timestamp()
        order by d.drawn_at desc, d.id desc limit 1
    """),
        {"e": e, "u": user["id"], "draw_id": draw_id},
    )
    if not f:
        fail(404, "audio_missing", "Няма такъв запис.")
    return playback(db, e, f, request)
