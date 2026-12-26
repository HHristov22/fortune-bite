"""Event configuration, contribution and publication. All writes serialize on the event."""

import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from unicodedata import normalize
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field, field_validator
from sqlalchemy import text

from catalog import canonical
from core import DB, User, fail, limit
from groups import (
    Input,
    Mode,
    Name,
    Target,
    Voice,
    audit,
    check_voice,
    forbidden,
    membership,
    missing,
    one,
    rows,
)
from stock import STOCK_SQL

router = APIRouter(tags=["events"])
AudioMode = Literal["required", "text_only"]
Text = Annotated[str, Field(min_length=1, max_length=400)]
Version = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]


class NewEvent(Input):
    title: Name


class Action(Input):
    expected_version: Version


class Fill(Action):
    count: Target | None = None


class Collect(Action):
    confirm: bool = Field(default=False, strict=True)
    draft: bool = Field(default=False, strict=True)


class Publish(Action):
    mode: Literal["now", "scheduled"]


WriterMode = Literal["self", "all", "selected"]


class Writers(Input):
    writer_mode: WriterMode
    writer_ids: list[UUID] = Field(default_factory=list, max_length=200)


class SetWriters(Action, Writers):
    pass


class Edit(Action):
    title: Name | None = None
    participant_ids: list[UUID] | None = Field(default=None, max_length=200)
    writers: Writers | None = None
    voice_id: Voice | None = None
    timezone: str | None = Field(default=None, max_length=80)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    audio_mode: AudioMode | None = None

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, v):
        if v is not None:
            try:
                ZoneInfo(v)
            except (ValueError, ZoneInfoNotFoundError) as err:
                raise ValueError("Invalid zone") from err
        return v

    @field_validator("starts_at", "ends_at", mode="before")
    @classmethod
    def timestamp(cls, v):
        if v is not None and not isinstance(v, str):
            raise ValueError("Provide ISO date and offset")
        return v


class Write(Input):
    display_text: Text
    spoken_text: Text | None = None


class Revise(Write):
    content_version: Version


class Event(BaseModel):
    id: UUID
    group_id: UUID
    title: str
    target_count: int
    source_mode: Mode
    status: Literal[
        "draft", "collecting", "preparing", "ready", "scheduled", "open", "closed"
    ]
    version: int
    starts_at: datetime | None
    ends_at: datetime | None
    timezone: str
    voice_id: Voice
    audio_mode: AudioMode
    is_participant: bool
    count: int
    total: int
    remaining: int
    pending: int
    failed: int
    can_write: bool


class Fortune(BaseModel):
    id: UUID
    display_text: str
    spoken_text: str
    author_username: str | None
    author_id: UUID | None
    source: Literal["builtin", "manual"]
    content_version: int


class Contributions(Event):
    fortunes: list[Fortune]
    can_add: bool
    can_manage: bool


class Management(Event):
    writer_mode: WriterMode
    writing_host_id: UUID
    writer_ids: list[UUID]
    participant_ids: list[UUID]
    fortunes: list[Fortune]
    drawn_count: int


class Filled(Event):
    added: int


WRITE_ACCESS = """(e.writer_mode='all' OR
   (e.writer_mode='self' AND coalesce(e.writing_host_id,e.created_by)=:u AND EXISTS (
       SELECT FROM memberships m WHERE m.group_id=e.group_id AND m.user_id=:u
         AND m.role IN ('owner','admin') AND m.status='active'))
   OR (e.writer_mode='selected' AND EXISTS (
       SELECT FROM event_writers w WHERE w.event_id=e.id AND w.user_id=:u)))"""
EVENT = f"""SELECT e.id,e.title,e.group_id,e.version,s.added AS target_count,e.source_mode,e.timezone,
    {WRITE_ACCESS} AS can_write,e.writer_mode,coalesce(e.writing_host_id,e.created_by) AS writing_host_id,
    e.starts_at,e.ends_at,e.voice_id,e.audio_mode,
    CASE WHEN e.status IN ('open','scheduled') AND e.ends_at<=clock_timestamp() THEN 'closed'
         WHEN e.status='scheduled' AND e.starts_at<=clock_timestamp() THEN 'open' ELSE e.status END AS status,
    EXISTS(SELECT FROM event_participants p WHERE p.event_id=e.id AND p.user_id=:u) AS is_participant,
    s.added AS count,s.total,s.remaining,s.pending,s.failed FROM events e CROSS JOIN LATERAL ({STOCK_SQL}) s """
FORTUNES = """SELECT id,display_text,coalesce(spoken_text,display_text) AS spoken_text,author_username,author_id,content_version,
    CASE WHEN author_id IS NULL THEN 'builtin' ELSE 'manual' END AS source FROM fortunes WHERE event_id=:e """
VISIBLE = f"""(
    (e.status IN ('collecting','preparing','ready','scheduled','open','closed')
      AND (e.status IN ('collecting','preparing','ready') OR coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp())
      AND EXISTS(SELECT FROM event_participants p WHERE p.event_id=e.id AND p.user_id=:u))
    OR (e.status IN ('collecting','preparing','ready','scheduled','open') AND {WRITE_ACCESS}
      AND (e.ends_at IS NULL OR e.ends_at>clock_timestamp()))
)"""


def summary(db, e, u):
    return one(db, EVENT + "WHERE e.id=:e", e=e, u=u)


def stale(version):
    raise HTTPException(
        409,
        {
            "code": "version_conflict",
            "version": version,
            "message": "Има нови промени. Обнови страницата.",
        },
    )


def conflict(message, code="invalid_state"):
    fail(409, code, message)


def locked(db, e, u, allowed, action=None, *, contribution=False, moderate=False):
    event = one(db, "SELECT * FROM events WHERE id=:e FOR UPDATE", e=e)
    if not event:
        missing()
    role = membership(db, event.group_id, u, host=not contribution)
    if contribution and not (moderate and role != "member"):
        if not db.scalar(
            text(f"SELECT {WRITE_ACCESS} FROM events e WHERE e.id=:e"), {"e": e, "u": u}
        ):
            forbidden()
    if action and action.expected_version != event.version:
        stale(event.version)
    if event.status not in allowed:
        conflict("Действието не е разрешено на този етап.")
    return event, role


def changed(db, event, u, action=None, status=None):
    db.execute(
        text(
            "UPDATE events SET version=version+1,status=coalesce(:status,status) WHERE id=:e"
        ),
        {"e": event.id, "status": status},
    )
    if action:
        audit(db, event.group_id, u, action, event.id)
    return summary(db, event.id, u)


@router.get("/groups/{g}/events", response_model=list[Event])
def list_events(g: UUID, db: DB, user: User):
    u = user["id"]
    host = membership(db, g, u) != "member"
    return rows(
        db,
        EVENT
        + """WHERE e.group_id=:g AND (e.status NOT IN ('closed','scheduled','open')
        OR coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp()) AND (:host OR """
        + VISIBLE
        + ") ORDER BY e.created_at DESC",
        g=g,
        u=u,
        host=host,
    )


@router.post("/groups/{g}/events", response_model=Event, status_code=201)
def create_event(g: UUID, data: NewEvent, db: DB, user: User):
    u = user["id"]
    limit(db, f"event:{u}", 50, 3600)
    membership(db, g, u, host=True, lock=True)
    event = one(
        db,
        """INSERT INTO events(group_id,created_by,title,target_count,source_mode,voice_id,model_revision)
        SELECT id,:u,:title,1,'mixed',default_voice_id,'unprepared'
        FROM groups WHERE id=:g RETURNING id""",
        u=u,
        g=g,
        title=data.title,
    )
    audit(db, g, u, "event.create", event.id)
    return summary(db, event.id, u)


def readable(db, e, u, host=False):
    found = one(
        db,
        """SELECT group_id FROM events WHERE id=:e AND (status NOT IN ('closed','scheduled','open') OR coalesce(purge_after,ends_at+interval '2160 hours')>clock_timestamp()) FOR SHARE""",
        e=e,
    )
    if not found:
        missing()
    role = membership(db, found.group_id, u, host=host)
    event = one(
        db,
        EVENT + "WHERE e.id=:e AND (:host OR " + VISIBLE + ")",
        e=e,
        u=u,
        host=role != "member",
    )
    if not event:
        missing()
    return {**event, "can_manage": role != "member"}


@router.get("/events/{e}/manage", response_model=Management)
def management(e: UUID, db: DB, user: User):
    event = readable(db, e, user["id"], host=True)
    return {
        **event,
        "participant_ids": participants(db, e),
        "writer_ids": list(
            db.scalars(
                text(
                    "SELECT user_id FROM event_writers WHERE event_id=:e ORDER BY user_id"
                ),
                {"e": e},
            )
        ),
        "fortunes": rows(db, FORTUNES + "ORDER BY id", e=e),
        "drawn_count": db.scalar(
            text("SELECT count(DISTINCT user_id) FROM draws WHERE event_id=:e"),
            {"e": e},
        ),
    }


def participants(db, e):
    return list(
        db.scalars(
            text(
                "SELECT user_id FROM event_participants WHERE event_id=:e ORDER BY user_id"
            ),
            {"e": e},
        )
    )


def validate_people(db, g, ids):
    if len(set(ids)) != len(ids):
        conflict(
            "Има повторени участници.",
            "invalid_participants",
        )
    active = rows(
        db,
        """SELECT m.user_id FROM memberships m JOIN users u ON u.id=m.user_id
        WHERE m.group_id=:g AND m.user_id=ANY(:ids) AND m.status='active' AND u.disabled_at IS NULL
        ORDER BY m.user_id FOR SHARE OF m,u""",
        g=g,
        ids=ids,
    )
    if len(active) != len(ids):
        conflict("Избери само активни членове.", "inactive_participant")


def set_writers(db, event, u, data):
    if (data.writer_mode == "selected") != bool(data.writer_ids):
        fail(
            422,
            "invalid_writers",
            "За избрани хора посочи поне един член. За другите режими не изпращай списък.",
        )
    validate_people(db, event.group_id, data.writer_ids)
    db.execute(text("DELETE FROM event_writers WHERE event_id=:e"), {"e": event.id})
    if data.writer_ids:
        db.execute(
            text(
                "INSERT INTO event_writers(event_id,group_id,user_id) VALUES (:e,:g,:u)"
            ),
            [{"e": event.id, "g": event.group_id, "u": uid} for uid in data.writer_ids],
        )
    db.execute(
        text("UPDATE events SET writer_mode=:mode,writing_host_id=:u WHERE id=:e"),
        {"e": event.id, "mode": data.writer_mode, "u": u},
    )


@router.put("/events/{e}/writers", response_model=Event)
def change_writers(e: UUID, data: SetWriters, db: DB, user: User):
    u = user["id"]
    event, _ = locked(
        db,
        e,
        u,
        {"draft", "collecting", "ready", "preparing", "open", "scheduled"},
        data,
    )
    if event.status in ("open", "scheduled") and event.ends_at <= db.scalar(
        text("SELECT clock_timestamp()")
    ):
        conflict("Тегленето е приключило.")
    set_writers(db, event, u, data)
    return changed(db, event, u, "event.writers")


@router.patch("/events/{e}", response_model=Event)
def edit(e: UUID, data: Edit, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"draft"}, data)
    fields = (
        "title",
        "timezone",
        "voice_id",
        "starts_at",
        "ends_at",
        "audio_mode",
    )
    values = {k: event[k] for k in fields}
    for key in data.model_fields_set.intersection(fields):
        value = getattr(data, key)
        if value is None and key not in {"starts_at", "ends_at"}:
            fail(422, "invalid_value", "Попълни задължителните полета.")
        values[key] = value
    start, end = values["starts_at"], values["ends_at"]
    # UTC identifies an instant. If a local offset was supplied, it must be
    # one of the offsets actually used by that zone at that instant.
    zone = ZoneInfo(values["timezone"])
    for dt in (data.starts_at, data.ends_at):
        if dt is not None:
            if dt.year < 2 or dt.year > 9998:
                fail(422, "invalid_dates", "Избери валидна година.")
            if (
                dt.utcoffset()
                and dt.astimezone(UTC).astimezone(zone).utcoffset() != dt.utcoffset()
            ):
                fail(
                    422,
                    "invalid_offset",
                    "Часът не съществува в избраната зона. Провери отместването.",
                )
    if start and end and start >= end:
        fail(422, "invalid_dates", "Краят трябва да бъде след началото.")
    if values["audio_mode"] == "required":
        check_voice(db, values["voice_id"])
    ids = (
        data.participant_ids
        if data.participant_ids is not None
        else participants(db, e)
    )
    validate_people(db, event.group_id, ids)
    if data.writers:
        set_writers(db, event, u, data.writers)
    if data.participant_ids is not None:
        db.execute(text("DELETE FROM event_participants WHERE event_id=:e"), {"e": e})
        if ids:
            db.execute(
                text(
                    "INSERT INTO event_participants(event_id,group_id,user_id) VALUES (:e,:g,:u)"
                ),
                [{"e": e, "g": event.group_id, "u": uid} for uid in ids],
            )
    db.execute(
        text("""UPDATE events SET title=:title,
        timezone=:timezone,voice_id=:voice_id,starts_at=:starts_at,ends_at=:ends_at,audio_mode=:audio_mode WHERE id=:e"""),
        {**values, "e": e},
    )
    return changed(db, event, u, "event.edit")


@router.post("/events/{e}/collect", response_model=Event)
def collect(e: UUID, data: Collect, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"draft", "collecting", "preparing", "ready"}, data)
    if event.status != "draft" and not data.confirm:
        conflict("Потвърди връщането към редакция.", "confirm_required")
    if event.status in {"preparing", "ready"} and event.audio_mode == "required":
        from audio import invalidate

        invalidate(db, e)
    return changed(
        db, event, u, "event.collect", "draft" if data.draft else "collecting"
    )


@router.get("/events/{e}/contributions/me", response_model=Contributions)
def contributions(e: UUID, db: DB, user: User):
    u = user["id"]
    event = readable(db, e, u)
    return {
        **event,
        "fortunes": rows(db, FORTUNES + " AND author_id=:u ORDER BY id", e=e, u=u),
        "can_add": event["can_write"]
        and event["status"] in ("collecting", "ready", "open", "scheduled")
        and event["count"] < 200,
    }


def validate_spoken(value):
    spoken = normalize("NFC", value)
    if re.search(r"\S{101}", spoken):
        fail(422, "invalid_spoken", "Раздели дългите думи в прочита до 100 знака.")
    if re.search(r"[\[\]]", normalize("NFKC", spoken)) or not re.search(
        r"[а-яА-Яa-zA-Z0-9]", spoken
    ):
        fail(
            422,
            "invalid_spoken",
            "Въведи прочит с букви или цифри, без квадратни скоби.",
        )


def fortune_fields(db, event, data, exclude=None):
    spoken = data.spoken_text or data.display_text
    if event.audio_mode == "required" or data.spoken_text:
        validate_spoken(spoken)
    key = canonical(data.display_text)
    if len(key) > 500:
        fail(422, "long_key", "Съкрати текста.")
    if one(
        db,
        "SELECT id FROM fortunes WHERE event_id=:e AND normalized_key=:key AND id IS DISTINCT FROM :f",
        e=event.id,
        key=key,
        f=exclude,
    ):
        conflict("Такъв късмет вече е добавен.", "duplicate")
    return {"e": event.id, "display": data.display_text, "spoken": spoken, "key": key}


def reserve(db, event, size):
    """The event lock serializes additions and publication."""
    if event.status != "collecting" and (
        not event.ends_at
        or event.ends_at <= db.scalar(text("SELECT clock_timestamp()"))
    ):
        conflict("Тегленето е приключило.")
    count = db.scalar(
        text("SELECT count(*) FROM fortunes WHERE event_id=:e"), {"e": event.id}
    )
    if count + size > 200:
        conflict("Можеш да добавиш до 200 късмета за един повод.", "capacity_full")


def sync_size(db, event):
    # Legacy NOT NULL columns remain compatible with existing audio jobs.
    db.execute(
        text("""UPDATE events SET target_count=greatest(1,n),
      source_mode=CASE WHEN n=0 THEN 'mixed' WHEN manual=0 THEN 'builtin' WHEN manual=n THEN 'manual' ELSE 'mixed' END
      FROM (SELECT count(*) n,count(author_id) manual FROM fortunes WHERE event_id=:e) parts
      WHERE events.id=:e"""),
        {"e": event.id},
    )


def finish_addition(db, event, u, action):
    sync_size(db, event)
    status = None
    if (
        event.status in {"open", "scheduled", "ready"}
        and event.audio_mode == "required"
    ):
        from audio import enqueue_new

        enqueue_new(db, event.id)
        if event.status == "ready":
            status = "preparing"
    return changed(db, event, u, action, status)


@router.post("/events/{e}/fortunes", status_code=201, response_model=Event)
def add_fortune(e: UUID, data: Write, db: DB, user: User):
    u = user["id"]
    event, _ = locked(
        db, e, u, {"collecting", "ready", "open", "scheduled"}, contribution=True
    )
    reserve(db, event, 1)
    values = fortune_fields(db, event, data)
    db.execute(
        text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
        VALUES(:e,:g,:u,:display,:spoken,:key)"""),
        {**values, "g": event.group_id, "u": u},
    )
    return finish_addition(db, event, u, "fortune.add")


def check_author(db, e, f, u, version, moderator=False):
    fortune = one(
        db,
        "SELECT author_id,content_version FROM fortunes WHERE event_id=:e AND id=:f",
        e=e,
        f=f,
    )
    if not fortune:
        missing()
    if not moderator and fortune.author_id != u:
        forbidden()
    if version != fortune.content_version:
        stale(fortune.content_version)


@router.patch("/events/{e}/fortunes/{f}", response_model=Event)
def update_fortune(e: UUID, f: UUID, data: Revise, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"collecting"}, contribution=True)
    check_author(db, e, f, u, data.content_version)
    values = fortune_fields(db, event, data, f)
    db.execute(
        text("""UPDATE fortunes SET display_text=:display,spoken_text=:spoken,normalized_key=:key,
        content_version=content_version+1 WHERE event_id=:e AND id=:f"""),
        {**values, "f": f},
    )
    return changed(db, event, u)


@router.delete("/events/{e}/fortunes/{f}", response_model=Event)
def remove_fortune(
    e: UUID,
    f: UUID,
    db: DB,
    user: User,
    if_match: Annotated[str, Header(pattern=r'^(?:[0-9]{1,19}|"[0-9]{1,19}")$')],
):
    u = user["id"]
    event, role = locked(db, e, u, {"collecting"}, contribution=True, moderate=True)
    check_author(db, e, f, u, int(if_match.strip('"')), role != "member")
    db.execute(
        text("DELETE FROM fortunes WHERE event_id=:e AND id=:f"), {"e": e, "f": f}
    )
    sync_size(db, event)
    return changed(db, event, u, "fortune.remove")


@router.post("/events/{e}/fill-builtin", response_model=Filled)
def fill(e: UUID, data: Fill, db: DB, user: User):
    u = user["id"]
    event, _ = locked(
        db, e, u, {"collecting", "ready", "open", "scheduled"}, data, contribution=True
    )
    free = data.count or 1
    reserve(db, event, free)
    added = db.execute(
        text("""INSERT INTO fortunes(event_id,group_id,builtin_id,display_text,spoken_text,normalized_key)
        SELECT :e,:g,b.id,b.display_text,b.spoken_text,b.normalized_key FROM builtin_fortunes b
        WHERE b.active AND NOT EXISTS(SELECT FROM fortunes f WHERE f.event_id=:e AND f.normalized_key=b.normalized_key)
        ORDER BY random() LIMIT :free RETURNING id"""),
        {"e": e, "g": event.group_id, "free": free},
    ).all()
    if len(added) != free:
        conflict(
            f"Не достигат {free - len(added)} късмета в каталога.", "catalog_shortage"
        )
    return {**finish_addition(db, event, u, "fortune.fill"), "added": free}


def validate_event(db, event):
    ids = participants(db, event.id)
    if not ids:
        conflict("Избери поне един участник.", "no_participants")
    validate_people(db, event.group_id, ids)
    if not db.scalar(
        text("SELECT 1 FROM fortunes WHERE event_id=:e LIMIT 1"), {"e": event.id}
    ):
        conflict("Добави поне един късмет.", "incomplete")
    if not event.ends_at or event.ends_at <= db.scalar(
        text("SELECT clock_timestamp()")
    ):
        conflict("Избери бъдещ краен час.", "invalid_end")
    if event.audio_mode == "required":
        check_voice(db, event.voice_id)
        for spoken in db.scalars(
            text(
                "SELECT coalesce(spoken_text,display_text) FROM fortunes WHERE event_id=:e"
            ),
            {"e": event.id},
        ):
            validate_spoken(spoken)


@router.post(
    "/events/{e}/prepare", response_model=Event, responses={202: {"model": Event}}
)
def prepare(e: UUID, data: Action, db: DB, user: User, response: Response):
    u = user["id"]
    event, _ = locked(db, e, u, {"collecting"}, data)
    validate_event(db, event)
    sync_size(db, event)
    status = "ready"
    if event.audio_mode == "required":
        try:
            from audio import MODEL_REVISION, enqueue
        except ModuleNotFoundError:
            fail(503, "audio_unavailable", "Услугата за звук не е достъпна.")
        db.execute(
            text(
                "UPDATE events SET status='preparing',model_revision=:model WHERE id=:e"
            ),
            {"e": e, "model": MODEL_REVISION},
        )
        if not enqueue(db, e):
            status = "preparing"
            response.status_code = 202
    return changed(db, event, u, "event.prepare", status)


@router.post("/events/{e}/text-only", response_model=Event)
def text_only(e: UUID, data: Action, db: DB, user: User):
    from audio import invalidate

    u = user["id"]
    event, _ = locked(db, e, u, {"preparing", "ready"}, data)
    invalidate(db, e)
    db.execute(
        text(
            "UPDATE events SET audio_mode='text_only',model_revision='unprepared' WHERE id=:e"
        ),
        {"e": e},
    )
    return changed(db, event, u, "event.text_only", "ready")


@router.post("/events/{e}/publish", response_model=Event)
def publish(e: UUID, data: Publish, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"ready"}, data)
    validate_event(db, event)
    if event.audio_mode == "required":
        from audio import ready

        if not ready(db, e):
            conflict("Изчакай всички записи.", "audio_pending")
    now = db.scalar(text("SELECT clock_timestamp()"))
    if data.mode == "scheduled":
        if not event.starts_at or event.starts_at <= now:
            conflict("Избери бъдещ начален час.", "invalid_start")
        status = "scheduled"
    else:
        db.execute(
            text("UPDATE events SET starts_at=:now WHERE id=:e"), {"e": e, "now": now}
        )
        status = "open"
    return changed(db, event, u, "event.publish", status)


@router.post("/events/{e}/close", response_model=Event)
def close(e: UUID, data: Action, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"scheduled", "open"}, data)
    when = min(event.ends_at, db.scalar(text("SELECT clock_timestamp()")))
    db.execute(
        text("""UPDATE events SET status='closed',closed_at=:when,purge_after=CAST(:when AS timestamptz)+interval '2160 hours'
        WHERE id=:e"""),
        {"e": e, "when": when},
    )
    return changed(db, event, u, "event.close")
