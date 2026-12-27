"""Event configuration, contribution and publication. All writes serialize on the event."""

import re
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from unicodedata import normalize
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from catalog import canonical
from core import DB, User, fail, limit
from groups import (
    OCCASION_ORDER,
    Input,
    Name,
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


class Action(Input):
    expected_version: Version


class Fill(Action):
    count: Annotated[int, Field(strict=True, ge=1, le=200)] | None = None


class Collect(Action):
    confirm: bool = Field(default=False, strict=True)
    draft: bool = Field(default=False, strict=True)


class Publish(Action):
    mode: Literal["now"] = "now"


WriterMode = Literal["review", "all"]


class Writers(Input):
    writer_mode: WriterMode


class SetWriters(Action, Writers):
    pass


class EventSettings(Input):
    title: Name | None = None
    writers: Writers | None = None
    voice_id: Voice | None = None
    ends_on: date | None = None
    audio_mode: AudioMode | None = None

    @field_validator("ends_on", mode="before")
    @classmethod
    def calendar_day(cls, value):
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
        ):
            raise ValueError("Избери дата от календара.")
        return value


class Edit(EventSettings, Action):
    pass


class NewEvent(EventSettings):
    title: Name
    collect: bool = Field(default=False, strict=True)


def end_of_day(day: date) -> datetime:
    # Construct the next civil midnight, even for 23- and 25-hour days.
    if not 2 <= day.year <= 9998:
        fail(422, "invalid_dates", "Избери валидна година.")
    return datetime.combine(day + timedelta(days=1), time.min, ZoneInfo("Europe/Sofia"))


class Write(Input):
    expected_audio_mode: AudioMode | None = None
    display_text: Text
    spoken_text: Text | None = None


class Revise(Write):
    content_version: Version


class Event(BaseModel):
    id: UUID
    group_id: UUID
    title: str
    target_count: int
    source_mode: Literal["manual", "builtin", "mixed"]
    status: Literal[
        "draft", "collecting", "preparing", "ready", "scheduled", "open", "closed"
    ]
    version: int
    starts_at: datetime | None
    ends_at: datetime | None
    timezone: str
    voice_id: Voice
    audio_mode: AudioMode
    count: int
    total: int
    remaining: int
    pending: int
    failed: int
    can_write: bool
    read_only: bool
    writer_mode: WriterMode
    is_owner: bool


class Fortune(BaseModel):
    id: UUID
    display_text: str
    spoken_text: str
    author_username: str | None
    author_id: UUID | None
    source: Literal["builtin", "manual"]
    content_version: int


class Proposal(BaseModel):
    id: UUID
    display_text: str
    spoken_text: str | None
    author_username: str


class Details(Event):
    proposals: list[Proposal]


class Contributions(Details):
    fortunes: list[Fortune]
    can_add: bool
    can_manage: bool


class Management(Details):
    member_count: int
    fortunes: list[Fortune]
    drawn_count: int


class Filled(Event):
    added: int


READ_ONLY = (
    "(e.status='closed' OR (e.ends_at IS NOT NULL AND e.ends_at<=clock_timestamp()))"
)
EVENT = f"""SELECT e.id,e.title,e.group_id,e.version,s.added AS target_count,e.timezone,
    CASE WHEN s.added=0 THEN 'mixed' WHEN s.builtin_count=0 THEN 'manual'
         WHEN s.builtin_count=s.added THEN 'builtin' ELSE 'mixed' END AS source_mode,
    {READ_ONLY} AS read_only,NOT {READ_ONLY} AS can_write,e.writer_mode,
    EXISTS (SELECT FROM memberships m WHERE m.group_id=e.group_id AND m.user_id=:u
         AND m.role='owner' AND m.status='active') AS is_owner,
    e.starts_at,e.ends_at,e.voice_id,e.audio_mode,
    CASE WHEN e.status IN ('open','scheduled') AND e.ends_at<=clock_timestamp() THEN 'closed'
         WHEN e.status='scheduled' AND e.starts_at<=clock_timestamp() THEN 'open' ELSE e.status END AS status,
    s.added AS count,s.total,s.remaining,s.pending,s.failed FROM events e CROSS JOIN LATERAL ({STOCK_SQL}) s """
FORTUNES = """SELECT f.id,display_text,coalesce(spoken_text,display_text) AS spoken_text,
    u.username AS author_username,author_id,content_version,
    CASE WHEN builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source FROM fortunes f
    LEFT JOIN users u ON u.id=f.author_id AND u.disabled_at IS NULL
    WHERE event_id=:e """


def proposals(db, e, u, owner):
    return rows(
        db,
        """SELECT p.id,p.display_text,p.spoken_text,u.username AS author_username
        FROM fortune_proposals p JOIN users u ON u.id=p.user_id AND u.disabled_at IS NULL
        WHERE p.event_id=:e AND (:owner OR p.user_id=:u) ORDER BY p.created_at,p.id""",
        e=e,
        u=u,
        owner=owner,
    )


def summary(db, e, u):
    return one(db, EVENT + "WHERE e.id=:e", e=e, u=u)


def stale(version):
    raise HTTPException(
        409,
        {
            "code": "version_conflict",
            "version": version,
            "message": "Има промени. Обнови страницата и опитай отново.",
        },
    )


def conflict(message, code="invalid_state"):
    fail(409, code, message)


def locked(db, e, u, allowed, action=None, *, owner=False):
    event = one(db, "SELECT * FROM events WHERE id=:e FOR UPDATE", e=e)
    if not event:
        missing()
    role = membership(db, event.group_id, u, host=owner)
    if event.status == "closed" or (
        event.ends_at and event.ends_at <= db.scalar(text("SELECT clock_timestamp()"))
    ):
        conflict("Баницата вече е прибрана.")
    if action and action.expected_version != event.version:
        stale(event.version)
    if event.status not in allowed:
        conflict("Действието не е разрешено на този етап.")
    return event, role


def changed(db, event, u, *, status=None):
    # Recheck at the end of the transaction in case a lock wait crossed midnight.
    if not db.scalar(
        text("""UPDATE events SET version=version+1,status=coalesce(:status,status)
             WHERE id=:e AND (ends_at IS NULL OR ends_at>clock_timestamp()) RETURNING id"""),
        {"e": event.id, "status": status},
    ):
        conflict("Баницата вече е прибрана.")
    return summary(db, event.id, u)


class ArchivePage(BaseModel):
    items: list[Event]
    next_before: UUID | None


@router.get("/groups/{g}/events", response_model=list[Event] | ArchivePage)
def list_events(
    g: UUID,
    db: DB,
    user: User,
    view: Literal["current", "past"] | None = None,
    before: UUID | None = None,
):
    u = user["id"]
    membership(db, g, u)
    visible = """e.group_id=:g AND (e.status NOT IN ('closed','scheduled','open')
        OR coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp())"""
    if view != "past":
        if before is not None:
            fail(422, "invalid_cursor", "Избери миналите празници.")
        active = f"AND NOT {READ_ONLY}" if view == "current" else ""
        return rows(
            db, EVENT + f"WHERE {visible} {active} ORDER BY {OCCASION_ORDER}", g=g, u=u
        )

    # The first ten rows alone reach the lateral portion aggregates. The
    # eleventh is a lookahead so a full last page needs no empty request.
    cursor = ""
    if before is not None:
        cursor = """AND (coalesce(e.closed_at,e.ends_at),e.id) < (
            SELECT coalesce(c.closed_at,c.ends_at),c.id FROM events c
            WHERE c.id=:before AND c.group_id=:g AND
            (c.status='closed' OR c.ends_at<=clock_timestamp()))"""
    order = "coalesce(e.closed_at,e.ends_at) DESC,e.id DESC"
    page = rows(
        db,
        f"""WITH candidates AS MATERIALIZED (
            SELECT e.* FROM events e WHERE {visible} AND {READ_ONLY} {cursor}
            ORDER BY {order} LIMIT 11
        ), events AS MATERIALIZED (
            SELECT * FROM candidates e ORDER BY {order} LIMIT 10
        ), details AS ({EVENT})
        SELECT d.*,EXISTS(SELECT FROM candidates OFFSET 10) AS has_more
        FROM details d JOIN events e ON d.id=e.id ORDER BY {order}""",
        g=g,
        u=u,
        before=before,
    )
    return {
        "items": page,
        "next_before": page[-1].id if page and page[-1].has_more else None,
    }


@router.post("/groups/{g}/events", response_model=Event, status_code=201)
def create_event(g: UUID, data: NewEvent, db: DB, user: User):
    u = user["id"]
    limit(db, f"event:{u}", 50, 3600)
    membership(db, g, u, lock=True)
    event = one(
        db,
        """INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision)
        SELECT id,:u,:title,1,default_voice_id,'unprepared'
        FROM groups WHERE id=:g RETURNING id""",
        u=u,
        g=g,
        title=data.title,
    )
    if not data.model_fields_set - {"title", "collect"} and not data.collect:
        return summary(db, event.id, u)
    draft = one(db, "SELECT * FROM events WHERE id=:e", e=event.id)
    return save_settings(db, draft, u, data, start=data.collect)


def readable(db, e, u):
    found = one(
        db,
        """SELECT group_id FROM events WHERE id=:e AND (status NOT IN ('closed','scheduled','open') OR coalesce(purge_after,ends_at+interval '2160 hours')>clock_timestamp()) FOR SHARE""",
        e=e,
    )
    if not found:
        missing()
    role = membership(db, found.group_id, u)
    event = summary(db, e, u)
    return {
        **event,
        "can_manage": not event.read_only,
        "proposals": proposals(db, e, u, role == "owner")
        if not event.read_only or (event.is_owner and event.status != "closed")
        else [],
    }


@router.get("/events/{e}/manage", response_model=Management)
def management(e: UUID, db: DB, user: User):
    event = readable(db, e, user["id"])
    counts = one(
        db,
        """
        SELECT count(*) AS member_count,
          count(*) FILTER(WHERE EXISTS(SELECT FROM draws d WHERE d.event_id=:e AND d.user_id=m.user_id)) AS drawn_count
        FROM memberships m JOIN users u ON u.id=m.user_id
        WHERE m.group_id=:g AND m.status='active' AND u.disabled_at IS NULL
    """,
        e=e,
        g=event["group_id"],
    )
    return {
        **event,
        **counts,
        "fortunes": rows(
            db,
            FORTUNES + " AND (:owner OR f.author_id=:u) ORDER BY f.id",
            e=e,
            owner=event["is_owner"],
            u=user["id"],
        ),
    }


def set_writers(db, event, u, data):
    if event.writer_mode == data.writer_mode:
        return
    membership(db, event.group_id, u, host=True)
    # Previously proposed texts still require an explicit decision.
    db.execute(
        text("UPDATE events SET writer_mode=:mode WHERE id=:e"),
        {"e": event.id, "mode": data.writer_mode},
    )
    audit(db, event.group_id, u, "event.writers", event.id)


@router.put("/events/{e}/writers", response_model=Event)
def change_writers(e: UUID, data: SetWriters, db: DB, user: User):
    u = user["id"]
    event, _ = locked(
        db,
        e,
        u,
        {"draft", "collecting", "ready", "preparing", "open", "scheduled"},
        data,
        owner=True,
    )
    set_writers(db, event, u, data)
    return changed(db, event, u)


@router.patch("/events/{e}", response_model=Event)
def edit(e: UUID, data: Edit, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"draft"}, data)
    return save_settings(db, event, u, data)


def save_settings(db, event, u, data: EventSettings, *, start=False):
    e = event.id
    if start and not data.ends_on:
        conflict("Избери кога ще вдигнем трапезата.", "invalid_end")
    fields = ("title", "voice_id", "audio_mode")
    values = {k: event[k] for k in fields}
    for key in data.model_fields_set.intersection(fields):
        value = getattr(data, key)
        if value is None:
            fail(422, "invalid_value", "Попълни задължителните полета.")
        values[key] = value
    values["ends_at"] = event.ends_at
    if data.ends_on:
        deadline = end_of_day(data.ends_on)
        if deadline <= db.scalar(text("SELECT clock_timestamp()")):
            fail(422, "invalid_end", "Избери днешна или бъдеща дата.")
        values["ends_at"] = deadline
    if values["audio_mode"] == "required":
        if event.audio_mode == "text_only" and db.scalar(
            text(
                """select 1 from fortunes where event_id=:e and author_id is not null
                union all select 1 from fortune_proposals where event_id=:e limit 1"""
            ),
            dict(e=e),
        ):
            conflict(
                "Тези късмети са добавени без звук. За късмети с озвучаване започни нова баница.",
                "private_text",
            )
        check_voice(db, values["voice_id"])
    if data.writers:
        set_writers(db, event, u, data.writers)
    db.execute(
        text("""UPDATE events SET title=:title,
        timezone='Europe/Sofia',voice_id=:voice_id,starts_at=NULL,ends_at=:ends_at,audio_mode=:audio_mode WHERE id=:e"""),
        {**values, "e": e},
    )
    return changed(db, event, u, status="collecting" if start else None)


@router.post("/events/{e}/collect", response_model=Event)
def collect(e: UUID, data: Collect, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"draft", "collecting", "preparing", "ready"}, data)
    if not event.ends_at and not data.draft:
        conflict("Избери кога ще вдигнем трапезата.", "invalid_end")
    if event.status != "draft" and not data.confirm:
        conflict("Потвърди връщането към редакция.", "confirm_required")
    if event.status in {"preparing", "ready"} and event.audio_mode == "required":
        from audio import invalidate

        invalidate(db, e)
    return changed(db, event, u, status="draft" if data.draft else "collecting")


@router.get("/events/{e}/contributions/me", response_model=Contributions)
def contributions(e: UUID, db: DB, user: User):
    u = user["id"]
    event = readable(db, e, u)
    return {
        **event,
        "fortunes": rows(db, FORTUNES + " AND author_id=:u ORDER BY f.id", e=e, u=u),
        "can_add": event["can_write"]
        and event["status"] in ("collecting", "ready", "open", "scheduled")
        and event["count"] < 200,
    }


def validate_spoken(value):
    spoken = normalize("NFC", value)
    if re.search(r"\S{101}", spoken):
        fail(
            422,
            "invalid_spoken",
            "Всяка дума в текста за четене трябва да е до 100 знака.",
        )
    if re.search(r"[\[\]]", normalize("NFKC", spoken)) or not re.search(
        r"[а-яА-Яa-zA-Z0-9]", spoken
    ):
        fail(
            422,
            "invalid_spoken",
            "Текстът за четене трябва да съдържа букви или цифри и да е без квадратни скоби.",
        )


def fortune_fields(db, event, data, exclude=None):
    if data.expected_audio_mode and data.expected_audio_mode != event.audio_mode:
        conflict(
            "Настройката за звук е променена. Провери я и опитай отново.",
            "changed_audio_mode",
        )
    if event.audio_mode == "text_only" and data.spoken_text:
        fail(
            422,
            "text_only",
            "Тази баница е без озвучаване. Добави само текста на късмета.",
        )
    spoken = data.spoken_text or data.display_text
    if event.audio_mode == "required" or data.spoken_text:
        validate_spoken(spoken)
    key = canonical(data.display_text)
    if one(
        db,
        """SELECT id FROM fortunes WHERE event_id=:e AND normalized_key=:key AND id IS DISTINCT FROM :f
        UNION ALL SELECT id FROM fortune_proposals WHERE event_id=:e AND normalized_key=:key LIMIT 1""",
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
        conflict("Баницата вече е прибрана.")
    count = db.scalar(
        text("SELECT count(*) FROM fortunes WHERE event_id=:e"), {"e": event.id}
    )
    if count + size > 200:
        conflict("Една баница побира до 200 късмета.", "capacity_full")


def sync_size(db, event):
    # Audio preparation still uses target_count, whose minimum is one.
    db.execute(
        text("""UPDATE events SET target_count=greatest(1,
              (SELECT count(*) FROM fortunes WHERE event_id=:e)) WHERE id=:e"""),
        {"e": event.id},
    )


def finish_addition(db, event, u):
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
    return changed(db, event, u, status=status)


ADDING = {"collecting", "ready", "open", "scheduled"}


def requires_approval(event, role):
    return event.writer_mode == "review" and role != "owner"


@router.post("/events/{e}/fortunes", status_code=201, response_model=Event)
def add_fortune(e: UUID, data: Write, db: DB, user: User):
    u = user["id"]
    event, role = locked(db, e, u, ADDING)
    reserve(db, event, 1)
    values = fortune_fields(db, event, data)
    if requires_approval(event, role):
        if (
            db.scalar(
                text("SELECT count(*) FROM fortune_proposals WHERE event_id=:e"),
                {"e": e},
            )
            >= 200
        ):
            conflict("Изчакай прегледа на изпратените предложения.", "proposals_full")
        db.execute(
            text("""INSERT INTO fortune_proposals(event_id,group_id,user_id,display_text,spoken_text,normalized_key)
            VALUES(:e,:g,:u,:display,nullif(:spoken,:display),:key)"""),
            {**values, "g": event.group_id, "u": u},
        )
        return changed(db, event, u)
    return admit(db, event, values, author=u, actor=u)


def admit(db, event, values, *, author, actor):
    db.execute(
        text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
        VALUES(:e,:g,:u,:display,:spoken,:key)"""),
        {**values, "g": event.group_id, "u": author},
    )
    return finish_addition(db, event, actor)


@router.post("/events/{e}/proposals/{p}/approve", response_model=Event)
def approve(e: UUID, p: UUID, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, ADDING, owner=True)
    proposal = one(
        db, "SELECT * FROM fortune_proposals WHERE event_id=:e AND id=:p", e=e, p=p
    )
    if not proposal:
        missing()
    membership(db, event.group_id, proposal.user_id)
    reserve(db, event, 1)
    # Revalidate against current settings; rollback restores the proposal on failure.
    if not db.scalar(
        text("DELETE FROM fortune_proposals WHERE event_id=:e AND id=:p RETURNING id"),
        {"e": e, "p": p},
    ):
        missing()
    values = fortune_fields(
        db,
        event,
        Write(
            display_text=proposal.display_text,
            spoken_text=proposal.spoken_text
            if event.audio_mode == "required"
            else None,
        ),
    )
    return admit(db, event, values, author=proposal.user_id, actor=u)


@router.post("/events/{e}/proposals/{p}/reject", response_model=Event)
def reject(e: UUID, p: UUID, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, ADDING | {"preparing"}, owner=True)
    if not db.scalar(
        text("DELETE FROM fortune_proposals WHERE event_id=:e AND id=:p RETURNING id"),
        {"e": e, "p": p},
    ):
        missing()
    audit(db, event.group_id, u, "fortune.reject", e)
    return changed(db, event, u)


@router.delete("/events/{e}/proposals/{p}", response_model=Event)
def withdraw(e: UUID, p: UUID, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, ADDING | {"preparing", "draft"})
    if not db.scalar(
        text(
            "DELETE FROM fortune_proposals WHERE event_id=:e AND id=:p AND user_id=:u RETURNING id"
        ),
        {"e": e, "p": p, "u": u},
    ):
        missing()
    return changed(db, event, u)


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
    event, role = locked(db, e, u, {"collecting"})
    if requires_approval(event, role):
        forbidden()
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
    event, role = locked(db, e, u, {"collecting"})
    check_author(db, e, f, u, int(if_match.strip('"')), role == "owner")
    db.execute(
        text("DELETE FROM fortunes WHERE event_id=:e AND id=:f"), {"e": e, "f": f}
    )
    sync_size(db, event)
    audit(db, event.group_id, u, "fortune.remove", event.id)
    return changed(db, event, u)


@router.post("/events/{e}/fill-builtin", response_model=Filled)
def fill(e: UUID, data: Fill, db: DB, user: User):
    u = user["id"]
    event, role = locked(db, e, u, ADDING, data)
    if requires_approval(event, role):
        forbidden()
    free = data.count or 1
    reserve(db, event, free)
    added = db.execute(
        text("""INSERT INTO fortunes(event_id,group_id,builtin_id,display_text,spoken_text,normalized_key)
        SELECT :e,:g,b.id,b.display_text,b.spoken_text,b.normalized_key FROM builtin_fortunes b
        WHERE b.active AND NOT EXISTS(SELECT FROM fortunes f WHERE f.event_id=:e AND f.normalized_key=b.normalized_key)
        AND NOT EXISTS(SELECT FROM fortune_proposals p WHERE p.event_id=:e AND p.normalized_key=b.normalized_key)
        ORDER BY random() LIMIT :free RETURNING id"""),
        {"e": e, "g": event.group_id, "free": free},
    ).all()
    if len(added) != free:
        conflict(
            f"От каталога можеш да добавиш още най-много {len(added)}. Избери по-малък брой."
            if added
            else "Няма други късмети в каталога. Напиши свой късмет.",
            "catalog_shortage",
        )
    return {**finish_addition(db, event, u), "added": free}


def validate_event(db, event):
    if not db.scalar(
        text("SELECT 1 FROM fortunes WHERE event_id=:e LIMIT 1"), {"e": event.id}
    ):
        conflict("Добави поне един късмет.", "incomplete")
    if not event.ends_at or event.ends_at <= db.scalar(
        text("SELECT clock_timestamp()")
    ):
        conflict("Избери днешна или бъдеща дата.", "invalid_end")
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
            fail(
                503,
                "audio_unavailable",
                "В момента не можем да озвучим късметите. Опитай отново по-късно.",
            )
        db.execute(
            text(
                "UPDATE events SET status='preparing',model_revision=:model WHERE id=:e"
            ),
            {"e": e, "model": MODEL_REVISION},
        )
        if not enqueue(db, e):
            status = "preparing"
            response.status_code = 202
    return changed(db, event, u, status=status)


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
    return changed(db, event, u, status="ready")


@router.post("/events/{e}/publish", response_model=Event)
def publish(e: UUID, data: Publish, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"ready"}, data)
    validate_event(db, event)
    if event.audio_mode == "required":
        from audio import ready

        if not ready(db, e):
            conflict("Изчакай да озвучим всички късмети.", "audio_pending")
    now = db.scalar(text("SELECT clock_timestamp()"))
    if now >= event.ends_at:
        conflict("Баницата вече е прибрана.")
    db.execute(
        text("UPDATE events SET starts_at=:now WHERE id=:e"), {"e": e, "now": now}
    )
    return changed(db, event, u, status="open")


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
    audit(db, event.group_id, u, "event.close", event.id)
    result = changed(db, event, u)
    db.commit()
    from audio_lifecycle import flush_retired

    flush_retired()
    return result


@router.delete("/events/{e}/draft", status_code=204)
def discard_draft(
    e: UUID,
    db: DB,
    user: User,
    if_match: Annotated[str, Header(pattern=r'^(?:[0-9]{1,19}|"[0-9]{1,19}")$')],
):
    u = user["id"]
    event = one(db, "SELECT * FROM events WHERE id=:e FOR UPDATE", e=e)
    if not event:
        missing()
    membership(db, event.group_id, u, host=True)
    if event.version != int(if_match.strip('"')):
        stale(event.version)
    expired = event.ends_at and event.ends_at <= db.scalar(
        text("SELECT clock_timestamp()")
    )
    undated = event.status == "draft" and event.ends_at is None
    if event.status not in {"draft", "collecting", "preparing", "ready"} or not (
        expired or undated
    ):
        conflict("Можеш да изтриеш само изтекла чернова или чернова без дата.")
    audit(db, event.group_id, u, "draft.discard", e)
    db.execute(text("DELETE FROM events WHERE id=:e"), {"e": e})
    db.commit()
