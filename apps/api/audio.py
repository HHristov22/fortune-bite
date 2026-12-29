"""Authenticated recording status, retries and byte serving."""

import re
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

import audio_store as store
from audio_queue import STORAGE_ERRORS, matches_fingerprint, reset, sample_key, versions
from core import DB, User, fail

router = APIRouter()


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
        total=len(items),
        ready=sum(i.status == "ready" for i in items),
        failed=sum(i.status == "failed" for i in items),
        items=items,
    )


class Retry(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RetryResult(BaseModel):
    status: Literal["queued"]


@router.post("/events/{e}/fortunes/{f}/retry", status_code=202)
def retry(e: UUID, f: UUID, db: DB, user: User, body: Retry) -> RetryResult:
    event = audio_member(db, e, user, True)
    for r in versions(db, e):
        if (
            event.status in ("preparing", "ready", "scheduled", "open")
            and r.fortune_id == f
            and r.status == "failed"
            and matches_fingerprint(r)
        ):
            reset(db, r.asset_id)
            return RetryResult(status="queued")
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
