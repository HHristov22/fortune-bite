"""One event row serializes all allocations, including their time checks."""

import secrets
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from core import DB, User, fail
from stock import AVAILABLE, stock

router = APIRouter(tags=["draws"])


class DrawRequest(BaseModel):
    request_id: UUID = UUID(int=0)
    model_config = ConfigDict(extra="forbid")


class Result(BaseModel):
    draw_id: UUID
    event_id: UUID
    display_text: str
    source: Literal["builtin", "manual"]
    author_username: str | None
    drawn_at: datetime
    audio_url: str | None


class History(Result):
    title: str
    group_name: str
    available_until: datetime


class Personal(BaseModel):
    title: str
    status: str
    timezone: str
    starts_at: datetime | None
    ends_at: datetime | None
    available_until: datetime | None
    can_draw: bool
    total: int
    remaining: int
    results: list[Result]
    result: Result | None


RESULT_SQL = """
SELECT d.id AS draw_id,d.event_id,f.display_text,f.author_username,d.drawn_at,
CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source,
CASE WHEN e.audio_mode='required' THEN '/api/v1/events/' || e.id || '/me/audio?draw_id=' || d.id END AS audio_url,
e.title,g.name AS group_name,COALESCE(e.purge_after,e.ends_at+interval '2160 hours') AS available_until
FROM draws d JOIN fortunes f ON f.event_id=d.event_id AND f.id=d.fortune_id
JOIN events e ON e.id=d.event_id JOIN groups g ON e.group_id=g.id
JOIN memberships m ON m.group_id=g.id AND m.user_id=d.user_id
WHERE d.user_id=:u AND m.status='active' AND g.archived_at IS NULL
"""


@router.get("/history")
def history(db: DB, user: User) -> list[History]:
    return [
        History.model_validate(r)
        for r in db.execute(
            text(
                RESULT_SQL
                + """
    AND coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp()
    ORDER BY d.drawn_at DESC"""
            ),
            {"u": user["id"]},
        ).mappings()
    ]


def personal(db, e, user):
    p = {"e": e, "u": user["id"]}
    event = (
        db.execute(text("SELECT * FROM events WHERE id=:e FOR UPDATE"), p)
        .mappings()
        .first()
    )
    if not event or not db.scalar(
        text("""
    SELECT true FROM event_participants ep JOIN memberships m USING(group_id,user_id)
    JOIN users u ON u.id=m.user_id JOIN groups g ON g.id=m.group_id
    WHERE ep.event_id=:e AND ep.user_id=:u AND m.status='active' AND u.disabled_at IS NULL
      AND g.archived_at IS NULL FOR SHARE OF m,u,g"""),
        p,
    ):
        fail(404, "not_found", "Този повод не е достъпен.")
    now = db.scalar(text("SELECT clock_timestamp()"))
    status = event.status
    deadline = event.purge_after or (
        event.ends_at + timedelta(days=90) if event.ends_at else None
    )
    if status in ("scheduled", "open"):
        if event.ends_at and now >= event.ends_at:
            status = "closed"
            db.execute(
                text("""UPDATE events SET status='closed',closed_at=ends_at,
            purge_after=ends_at+interval '2160 hours',version=version+1 WHERE id=:e"""),
                p,
            )
        elif status == "scheduled" and now >= event.starts_at:
            status = "open"
            db.execute(
                text("UPDATE events SET status='open',version=version+1 WHERE id=:e"), p
            )
    if deadline and deadline <= now and status == "closed":
        db.commit()
        fail(404, "expired", "Срокът на историята изтече.")
    results = (
        db.execute(text(RESULT_SQL + " AND d.event_id=:e ORDER BY d.drawn_at DESC"), p)
        .mappings()
        .all()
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
    state = personal(db, e, user)
    params = {"e": e, "u": user["id"], "r": body.request_id}
    query = text(RESULT_SQL + " AND d.event_id=:e AND d.request_id=:r")
    existing = db.execute(query, params).mappings().first()
    if existing:
        db.commit()
        return Result.model_validate(existing)
    if not state.can_draw:
        db.commit()
        if state.status == "open" and not state.remaining:
            fail(409, "no_fortunes", "Няма готови късмети.")
        fail(409, "not_open", "Тегленето не е отворено.")
    ids = db.scalars(
        text(f"""SELECT f.id FROM fortunes f JOIN events e ON e.id=f.event_id
        WHERE f.event_id=:e AND {AVAILABLE}"""),
        params,
    ).all()
    if not ids:
        fail(409, "no_fortunes", "Няма готови късмети.")
    params["f"] = secrets.choice(ids)
    db.execute(
        text(
            "INSERT INTO draws(event_id,user_id,fortune_id,request_id) VALUES (:e,:u,:f,:r)"
        ),
        params,
    )
    result = Result.model_validate(db.execute(query, params).mappings().one())
    db.commit()
    response.status_code = 201
    return result
