"""One event row serializes all allocations, including their time checks."""

import secrets
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from core import DB, User, fail
from stock import AVAILABLE, stock

router = APIRouter(tags=["draws"])


class DrawRequest(BaseModel):
    request_id: UUID = UUID(int=0)
    model_config = ConfigDict(extra="forbid")


class Result(BaseModel):
    request_id: UUID | None = None
    draw_id: UUID
    event_id: UUID
    display_text: str
    source: Literal["builtin", "manual"]
    author_name: str | None
    drawn_at: datetime
    audio_url: str | None


class ArchivedFortune(BaseModel):
    display_text: str
    source: Literal["builtin", "manual"]
    author_name: str | None
    audio_url: str | None


class History(Result):
    title: str
    group_name: str
    available_until: datetime | None
    accessible: bool


class Personal(BaseModel):
    title: str
    status: str
    timezone: str
    starts_at: datetime | None
    ends_at: datetime | None
    available_until: datetime | None
    can_draw: bool
    pending: int
    failed: int
    total: int
    remaining: int
    results: list[Result]
    result: Result | None


RESULT_SQL = """
SELECT d.request_id,d.id AS draw_id,d.event_id,f.display_text,a.first_name || ' ' || a.last_name AS author_name,d.drawn_at,
CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source,
CASE WHEN e.audio_mode='required' AND e.status IN ('open','scheduled') AND e.ends_at>clock_timestamp() THEN '/api/v1/events/' || e.id || '/me/audio?draw_id=' || d.id END AS audio_url,
e.title,g.name AS group_name,COALESCE(e.purge_after,e.ends_at+interval '2160 hours') AS available_until
FROM draws d JOIN fortunes f ON f.event_id=d.event_id AND f.id=d.fortune_id
LEFT JOIN users a ON a.id=f.author_id AND a.disabled_at IS NULL
JOIN events e ON e.id=d.event_id JOIN groups g ON e.group_id=g.id
JOIN memberships m ON m.group_id=g.id AND m.user_id=d.user_id
WHERE d.user_id=:u AND d.hidden_at IS NULL AND m.status='active' AND g.archived_at IS NULL
"""


def archive_access(db, e, u):
    # Closed published events are shared. Never expose a draft or an expired
    # collection, even when housekeeping has not run yet.
    mode = db.scalar(
        text("""SELECT e.audio_mode FROM events e
            JOIN groups g ON g.id=e.group_id AND g.archived_at IS NULL
            JOIN memberships m ON m.group_id=g.id AND m.status='active'
            JOIN users u ON u.id=m.user_id AND u.disabled_at IS NULL
            WHERE e.id=:e AND u.id=:u
              AND (e.status='closed' OR (e.status IN ('scheduled','open') AND e.ends_at<=clock_timestamp()))
              AND coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp()
            FOR SHARE OF e,g,m,u"""),
        {"e": e, "u": u},
    )
    if not mode:
        fail(404, "not_found", "Тази баница не е достъпна.")
    return mode


@router.get("/events/{e}/archive")
def archive(e: UUID, db: DB, user: User) -> list[ArchivedFortune]:
    archive_access(db, e, user["id"])
    # Do not join draws. The same list includes both claimed and unclaimed texts.
    return (
        db.execute(
            text("""SELECT f.display_text, u.first_name || ' ' || u.last_name AS author_name,
          CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source,
          NULL::text AS audio_url
          FROM fortunes f LEFT JOIN users u ON u.id=f.author_id AND u.disabled_at IS NULL
          WHERE f.event_id=:e ORDER BY f.id"""),
            {"e": e},
        )
        .mappings()
        .all()
    )


@router.get("/history")
def history(
    db: DB,
    user: User,
    event: UUID | None = None,
    before: UUID | None = None,
    draw: UUID | None = None,
    limit: int = Query(40, ge=1, le=100),
) -> list[History]:
    # An operational draw is optional. Only link back while access still exists.
    return (
        db.execute(
            text("""
    SELECT p.draw_id,p.event_id,coalesce(f.display_text,p.archived_text) AS display_text,
      p.source,p.drawn_at,a.first_name || ' ' || a.last_name AS author_name,
      coalesce(e.title,o.title) AS title,
      coalesce(CASE WHEN m.user_id IS NOT NULL THEN g.name END,
               o.legacy_group_name,'Трапеза') AS group_name,
      (g.archived_at IS NULL AND m.user_id IS NOT NULL AND d.id IS NOT NULL
       AND coalesce(e.purge_after,e.ends_at+interval '2160 hours','infinity')>clock_timestamp()) AS accessible,
      CASE WHEN g.archived_at IS NULL AND m.user_id IS NOT NULL AND d.id IS NOT NULL
        AND e.audio_mode='required' AND e.status IN ('open','scheduled') AND e.ends_at>clock_timestamp()
        THEN '/api/v1/events/' || e.id || '/me/audio?draw_id=' || d.id END AS audio_url,
      CASE WHEN e.status IN ('open','scheduled') AND e.audio_mode='required' AND e.ends_at>clock_timestamp()
        AND m.user_id IS NOT NULL AND g.archived_at IS NULL THEN e.ends_at END AS available_until
    FROM personal_fortunes p
    LEFT JOIN fortunes f ON f.event_id=p.event_id AND f.id=p.fortune_id
    LEFT JOIN archived_occasions o ON o.id=p.archive_id
    LEFT JOIN users a ON a.id=p.author_id AND a.disabled_at IS NULL
    LEFT JOIN draws d ON d.id=p.draw_id AND d.user_id=p.recipient_id AND d.hidden_at IS NULL
    LEFT JOIN events e ON e.id=f.event_id
    LEFT JOIN groups g ON g.id=coalesce(e.group_id,o.group_id)
    LEFT JOIN memberships m ON m.group_id=g.id AND m.user_id=p.recipient_id AND m.status='active'
    WHERE p.recipient_id=:u AND (CAST(:event AS uuid) IS NULL OR p.event_id=:event)
      AND (CAST(:draw AS uuid) IS NULL OR p.draw_id=:draw)
      AND (CAST(:before AS uuid) IS NULL OR (p.drawn_at,p.draw_id)<(
          SELECT drawn_at,draw_id FROM personal_fortunes WHERE draw_id=:before AND recipient_id=:u))
    ORDER BY p.drawn_at DESC,p.draw_id DESC LIMIT :limit
    """),
            dict(u=user["id"], event=event, draw=draw, before=before, limit=limit),
        )
        .mappings()
        .all()
    )


@router.delete("/history/{draw_id}", status_code=204)
def remove_history(draw_id: UUID, db: DB, user: User):
    p = dict(u=user["id"], d=draw_id)
    db.execute(text("UPDATE draws SET hidden_at=now() WHERE id=:d AND user_id=:u"), p)
    if not db.scalar(
        text(
            "DELETE FROM personal_fortunes WHERE draw_id=:d AND recipient_id=:u RETURNING draw_id"
        ),
        p,
    ):
        fail(404, "not_found", "Няма такъв късмет.")


def personal(db, e, user, *, allocate=False):
    p = {"e": e, "u": user["id"]}
    event = (
        db.execute(
            text(
                "SELECT * FROM events WHERE id=:e" + (" FOR UPDATE" if allocate else "")
            ),
            p,
        )
        .mappings()
        .first()
    )
    if not event or not db.scalar(
        text("""
    SELECT true FROM events e JOIN memberships m ON m.group_id=e.group_id
    JOIN users u ON u.id=m.user_id JOIN groups g ON g.id=m.group_id
    WHERE e.id=:e AND e.status<>'draft' AND m.user_id=:u AND m.status='active' AND u.disabled_at IS NULL
      AND g.archived_at IS NULL FOR SHARE OF m,u,g"""),
        p,
    ):
        fail(404, "not_found", "Тази баница не е достъпна.")
    now = db.scalar(text("SELECT clock_timestamp()"))
    status = event.status
    deadline = event.purge_after or (
        event.ends_at + timedelta(days=90) if event.ends_at else None
    )
    if status in ("scheduled", "open"):
        if event.ends_at and now >= event.ends_at:
            status = "closed"
            if allocate:
                db.execute(
                    text("""UPDATE events SET status='closed',closed_at=ends_at,
            purge_after=ends_at+interval '2160 hours',version=version+1 WHERE id=:e"""),
                    p,
                )
        elif status == "scheduled" and now >= event.starts_at:
            status = "open"
            if allocate:
                db.execute(
                    text(
                        "UPDATE events SET status='open',version=version+1 WHERE id=:e"
                    ),
                    p,
                )
    if deadline and deadline <= now and status == "closed":
        db.commit()
        fail(
            404,
            "expired",
            "Празникът приключи. Виж какво ти се падна в „Моите късмети“.",
        )
    results = (
        []
        if allocate
        else (
            db.execute(
                text(RESULT_SQL + " AND d.event_id=:e ORDER BY d.drawn_at DESC"), p
            )
            .mappings()
            .all()
        )
    )
    counts = stock(db, e)
    return Personal(
        title=event.title,
        status=status,
        timezone=event.timezone,
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        available_until=deadline,
        can_draw=status == "open"
        and counts["remaining"] > 0
        and (not event.starts_at or now >= event.starts_at)
        and bool(event.ends_at and now < event.ends_at),
        **counts,
        results=results,
        result=results[0] if results else None,
    )


@router.get("/events/{e}/me")
def mine(e: UUID, db: DB, user: User) -> Personal:
    return personal(db, e, user)


@router.post("/events/{e}/draw", responses={201: {"model": Result}})
def draw(e: UUID, body: DrawRequest, response: Response, db: DB, user: User) -> Result:
    state = personal(db, e, user, allocate=True)
    params = {"e": e, "u": user["id"], "r": body.request_id}
    query = text(RESULT_SQL + " AND d.event_id=:e AND d.request_id=:r")
    existing = db.execute(query, params).mappings().first()
    if existing:
        db.commit()
        return Result.model_validate(existing)
    if db.scalar(
        text(
            "SELECT 1 FROM draws WHERE user_id=:u AND event_id=:e AND request_id=:r AND hidden_at IS NOT NULL"
        ),
        params,
    ):
        fail(409, "removed", "Този късмет е премахнат от историята.")
    if not state.can_draw:
        db.commit()
        if state.status == "open" and not state.remaining:
            fail(409, "no_fortunes", "В момента няма готови парчета.")
        fail(409, "not_open", "В момента не можеш да си вземеш парче.")
    ids = db.scalars(
        text(f"""SELECT f.id FROM fortunes f JOIN events e ON e.id=f.event_id
        WHERE f.event_id=:e AND {AVAILABLE}"""),
        params,
    ).all()
    if not ids:
        fail(409, "no_fortunes", "В момента няма готови парчета.")
    params["f"] = secrets.choice(ids)
    if not db.scalar(
        text("""INSERT INTO draws(event_id,user_id,fortune_id,request_id)
            SELECT id,:u,:f,:r FROM events WHERE id=:e AND status='open'
              AND (starts_at IS NULL OR starts_at<=clock_timestamp())
              AND ends_at>clock_timestamp() RETURNING id"""),
        params,
    ):
        fail(409, "not_open", "Баницата вече е прибрана.")
    result = Result.model_validate(db.execute(query, params).mappings().one())
    db.commit()
    response.status_code = 201
    return result
