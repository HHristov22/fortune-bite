"""Event configuration, contribution and publication. All writes serialize on the event."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Response
from pydantic import BaseModel, Field, computed_field, field_validator
from sqlalchemy import text

import audio_queue
from audio_identity import MODEL_REVISION
from audio_lifecycle import drain_after_close
from contribution_policy import (
    ADDING,
    MAX_FORTUNES,
    MAX_PROPOSALS,
    can_write,
    requires_approval,
)
from core import DB, User, fail
from group_access import (
    OCCASION_ORDER,
    VISIBLE_OCCASION,
    audit,
    forbidden,
    membership,
    missing,
    one,
    rows,
)
from inputs import Input, ManualFortune, manual_values, validate_spoken
from occasion import AudioMode, WriterMode, calendar_day, end_of_day
from stock import STOCK_SQL
from voice_selection import Voice, check_voice

router = APIRouter(tags=["events"])

Version = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]


class Action(Input):
    expected_version: Version


class Fill(Action):
    builtin_ids: list[UUID] = Field(min_length=1, max_length=MAX_FORTUNES)
    expected_approval: bool | None = Field(default=None, strict=True)


class CatalogItem(BaseModel):
    id: UUID
    display_text: str
    added: bool


class Collect(Action):
    confirm: bool = Field(default=False, strict=True)
    draft: bool = Field(default=False, strict=True)


class Publish(Action):
    mode: Literal["now"] = "now"


class Writers(Input):
    writer_mode: WriterMode


class SetWriters(Action, Writers):
    pass


class EventSettings(Input):
    writers: Writers | None = None
    voice_id: Voice | None = None
    ends_on: date | None = None
    audio_mode: AudioMode | None = None

    validate_day = field_validator("ends_on", mode="before")(calendar_day)


class Edit(EventSettings, Action):
    pass


class FortuneContent(ManualFortune):
    expected_audio_mode: AudioMode | None = None


class Write(FortuneContent):
    expected_approval: bool | None = Field(default=None, strict=True)


class Revise(FortuneContent):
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
    read_only: bool
    writer_mode: WriterMode
    is_owner: bool

    @computed_field
    @property
    def can_write(self) -> bool:
        return can_write(self.status, self.ends_at, self.read_only)


class Fortune(BaseModel):
    id: UUID
    display_text: str
    author_name: str | None
    author_id: UUID | None
    source: Literal["builtin", "manual"]
    content_version: int
    drawn: bool


class Proposal(BaseModel):
    id: UUID
    source: Literal["builtin", "manual"]
    display_text: str
    author_name: str


class Details(Event):
    has_legacy: bool
    proposals: list[Proposal]


class Contributions(Details):
    fortunes: list[Fortune]
    can_manage: bool

    @computed_field
    @property
    def can_add(self) -> bool:
        return self.can_write and self.count < MAX_FORTUNES


class Management(Details):
    member_count: int
    fortunes: list[Fortune]
    drawn_count: int


class Filled(Event):
    added: int
    proposed: int


READ_ONLY = (
    "(e.status='closed' OR (e.ends_at IS NOT NULL AND e.ends_at<=clock_timestamp()))"
)
EVENT = f"""SELECT e.id,e.title,e.group_id,e.version,s.added AS target_count,e.timezone,
    CASE WHEN s.added=0 THEN 'mixed' WHEN s.builtin_count=0 THEN 'manual'
         WHEN s.builtin_count=s.added THEN 'builtin' ELSE 'mixed' END AS source_mode,
    {READ_ONLY} AS read_only,e.writer_mode,
    EXISTS (SELECT FROM memberships m WHERE m.group_id=e.group_id AND m.user_id=:u
         AND m.role='owner' AND m.status='active') AS is_owner,
    e.starts_at,e.ends_at,e.voice_id,e.audio_mode,
    CASE WHEN e.status IN ('open','scheduled') AND e.ends_at<=clock_timestamp() THEN 'closed'
         WHEN e.status='scheduled' AND e.starts_at<=clock_timestamp() THEN 'open' ELSE e.status END AS status,
    s.added AS count,s.total,s.remaining,s.pending,s.failed FROM events e CROSS JOIN LATERAL ({STOCK_SQL}) s """
FORTUNES = """SELECT f.id,display_text,
    EXISTS(SELECT FROM draws d WHERE d.event_id=f.event_id AND d.fortune_id=f.id) AS drawn,
    u.first_name || ' ' || u.last_name AS author_name,author_id,content_version,
    CASE WHEN builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source FROM fortunes f
    LEFT JOIN users u ON u.id=f.author_id AND u.disabled_at IS NULL
    WHERE event_id=:e """


def proposals(db, e, u, owner):
    return rows(
        db,
        """SELECT p.id,p.display_text,u.first_name || ' ' || u.last_name AS author_name,
        CASE WHEN p.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source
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
    if view != "past":
        if before is not None:
            fail(422, "invalid_cursor", "Избери миналите празници.")
        active = f"AND NOT {READ_ONLY}" if view == "current" else ""
        return rows(
            db,
            EVENT + f"WHERE {VISIBLE_OCCASION} {active} ORDER BY {OCCASION_ORDER}",
            g=g,
            u=u,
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
            SELECT e.* FROM events e WHERE {VISIBLE_OCCASION} AND {READ_ONLY} {cursor}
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


def readable(db, e, u):
    found = one(
        db,
        """SELECT b.group_id, EXISTS(SELECT FROM events x WHERE x.group_id=b.group_id
            AND x.legacy_extra) AS has_legacy
        FROM events b WHERE b.id=:e AND (b.status NOT IN ('closed','scheduled','open')
            OR coalesce(b.purge_after,b.ends_at+interval '2160 hours')>clock_timestamp())
        FOR SHARE OF b""",
        e=e,
    )
    if not found:
        missing()
    role = membership(db, found.group_id, u)
    event = summary(db, e, u)
    return {
        **event,
        "can_manage": event.is_owner and not event.read_only,
        "has_legacy": found.has_legacy,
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
        ADDING | {"draft"},
        data,
        owner=True,
    )
    set_writers(db, event, u, data)
    return changed(db, event, u)


@router.patch("/events/{e}", response_model=Event)
def edit(e: UUID, data: Edit, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"draft", "collecting", "open"}, data, owner=True)
    fields = ("voice_id", "audio_mode")
    values = {k: event[k] for k in fields}
    for key in data.model_fields_set.intersection(fields):
        value = getattr(data, key)
        if value is None:
            fail(422, "invalid_value", "Попълни задължителните полета.")
        values[key] = value
    audio_changed = any(values[key] != event[key] for key in fields)
    if audio_changed and db.scalar(
        text("SELECT EXISTS(SELECT FROM fortunes WHERE event_id=:e)"), {"e": e}
    ):
        conflict("След първия късмет можеш да промениш само срока и одобрението.")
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
                "Тези късмети са добавени без звук. За късмети с озвучаване сложи нова трапеза.",
                "private_text",
            )
    if audio_changed:
        check_voice(db, values["voice_id"], values["audio_mode"])
    if data.writers:
        set_writers(db, event, u, data.writers)
    db.execute(
        text("""UPDATE events SET
        timezone='Europe/Sofia',voice_id=:voice_id,ends_at=:ends_at,audio_mode=:audio_mode WHERE id=:e"""),
        {**values, "e": e},
    )
    # Saving the deadline is the only activation step for a legacy draft.
    start = event.status == "draft" and data.ends_on is not None
    return changed(db, event, u, status="collecting" if start else None)


@router.post("/events/{e}/collect", response_model=Event)
def collect(e: UUID, data: Collect, db: DB, user: User):
    u = user["id"]
    event, _ = locked(
        db, e, u, {"draft", "collecting", "preparing", "ready"}, data, owner=True
    )
    if not event.ends_at and not data.draft:
        conflict("Избери кога ще вдигнем трапезата.", "invalid_end")
    if event.status == "collecting" and not data.draft:
        # Older clients still send /collect after saving settings.
        return summary(db, e, u)
    if event.status != "draft" and not data.confirm:
        conflict("Потвърди връщането към редакция.", "confirm_required")
    if event.status in {"preparing", "ready"} and event.audio_mode == "required":
        audio_queue.invalidate(db, e)
    return changed(db, event, u, status="draft" if data.draft else "collecting")


@router.get("/events/{e}/contributions/me", response_model=Contributions)
def contributions(e: UUID, db: DB, user: User):
    u = user["id"]
    event = readable(db, e, u)
    return {
        **event,
        "fortunes": rows(db, FORTUNES + " AND author_id=:u ORDER BY f.id", e=e, u=u),
    }


def fortune_fields(db, event, data, exclude=None):
    if data.expected_audio_mode and data.expected_audio_mode != event.audio_mode:
        conflict(
            "Настройката за звук е променена. Провери я и опитай отново.",
            "changed_audio_mode",
        )
    values = manual_values(data, event.audio_mode)
    if one(
        db,
        """SELECT id FROM fortunes WHERE event_id=:e AND normalized_key=:key AND id IS DISTINCT FROM :f
        UNION ALL SELECT id FROM fortune_proposals WHERE event_id=:e AND normalized_key=:key LIMIT 1""",
        e=event.id,
        key=values["key"],
        f=exclude,
    ):
        conflict("Такъв късмет вече е добавен.", "duplicate")
    return {"e": event.id, **values}


def reserve(db, event, size):
    """The event lock serializes additions and publication."""
    if not event.ends_at or event.ends_at <= db.scalar(
        text("SELECT clock_timestamp()")
    ):
        conflict("Баницата вече е прибрана.")
    count = db.scalar(
        text("SELECT count(*) FROM fortunes WHERE event_id=:e"), {"e": event.id}
    )
    if count + size > MAX_FORTUNES:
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
    # Admission and opening are atomic. Stock excludes unfinished audio only.
    if event.status not in {"open", "scheduled"}:
        db.execute(
            text("""UPDATE events SET status='open',starts_at=clock_timestamp(),
            model_revision=:model WHERE id=:e AND ends_at>clock_timestamp()"""),
            {
                "e": event.id,
                "model": MODEL_REVISION
                if event.audio_mode == "required"
                else "unprepared",
            },
        )
    if event.audio_mode == "required":
        audio_queue.enqueue_new(db, event.id)
    return changed(db, event, u)


def reserve_proposals(db, e, size):
    pending = db.scalar(
        text("SELECT count(*) FROM fortune_proposals WHERE event_id=:e"), {"e": e}
    )
    if pending + size > MAX_PROPOSALS:
        conflict("Изчакай прегледа на изпратените предложения.", "proposals_full")


def checked_approval(event, role, data: Write | Fill) -> bool:
    # A guest can inherit the table even when its event version is unchanged.
    review = requires_approval(event.writer_mode, role)
    if data.expected_approval is not None and data.expected_approval != review:
        conflict(
            "Начинът на добавяне е променен. Провери го и опитай отново.",
            "approval_changed",
        )
    return review


@router.post("/events/{e}/fortunes", status_code=201, response_model=Event)
def add_fortune(e: UUID, data: Write, db: DB, user: User):
    u = user["id"]
    event, role = locked(db, e, u, ADDING)
    review = checked_approval(event, role, data)
    reserve(db, event, 1)
    values = fortune_fields(db, event, data)
    if review:
        reserve_proposals(db, e, 1)
        db.execute(
            text("""INSERT INTO fortune_proposals(event_id,group_id,user_id,display_text,normalized_key)
            VALUES(:e,:g,:u,:display,:key)"""),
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
    if proposal.builtin_id is not None:
        insert_catalog(db, event, [proposal.builtin_id], approved=proposal)
        return finish_addition(db, event, u)
    values = fortune_fields(
        db,
        event,
        Write(display_text=proposal.display_text),
    )
    return admit(db, event, values, author=proposal.user_id, actor=u)


@router.post("/events/{e}/proposals/{p}/reject", response_model=Event)
def reject(e: UUID, p: UUID, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, ADDING, owner=True)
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
    event, _ = locked(db, e, u, ADDING | {"draft"})
    if not db.scalar(
        text(
            "DELETE FROM fortune_proposals WHERE event_id=:e AND id=:p AND user_id=:u RETURNING id"
        ),
        {"e": e, "p": p, "u": u},
    ):
        missing()
    return changed(db, event, u)


def check_undrawn(db, e, f, version, *, author=None):
    fortune = one(
        db,
        "SELECT author_id,content_version FROM fortunes WHERE event_id=:e AND id=:f",
        e=e,
        f=f,
    )
    if not fortune:
        missing()
    if author is not None and fortune.author_id != author:
        forbidden()
    if db.scalar(
        text("SELECT EXISTS(SELECT FROM draws WHERE event_id=:e AND fortune_id=:f)"),
        {"e": e, "f": f},
    ):
        conflict("Това парче вече е изтеглено.", "already_drawn")
    if version != fortune.content_version:
        stale(fortune.content_version)


@router.patch("/events/{e}/fortunes/{f}", response_model=Event)
def update_fortune(e: UUID, f: UUID, data: Revise, db: DB, user: User):
    u = user["id"]
    event, role = locked(db, e, u, ADDING)
    if requires_approval(event.writer_mode, role):
        forbidden()
    check_undrawn(db, e, f, data.content_version, author=u)
    values = fortune_fields(db, event, data, f)
    db.execute(
        text("""UPDATE fortunes SET display_text=:display,spoken_text=:spoken,normalized_key=:key,
        content_version=content_version+1 WHERE event_id=:e AND id=:f"""),
        {**values, "f": f},
    )
    # Delete only the old version's assets. Object deletion is queued by PostgreSQL.
    db.execute(
        text("DELETE FROM audio_assets WHERE event_id=:e AND fortune_id=:f"),
        {"e": e, "f": f},
    )
    return finish_addition(db, event, u)


@router.delete("/events/{e}/fortunes/{f}", response_model=Event)
def remove_fortune(
    e: UUID,
    f: UUID,
    db: DB,
    user: User,
    if_match: Annotated[str, Header(pattern=r'^(?:[0-9]{1,19}|"[0-9]{1,19}")$')],
):
    u = user["id"]
    event, _ = locked(db, e, u, ADDING, owner=True)
    check_undrawn(db, e, f, int(if_match.strip('"')))
    db.execute(
        text("DELETE FROM fortunes WHERE event_id=:e AND id=:f"), {"e": e, "f": f}
    )
    sync_size(db, event)
    audit(db, event.group_id, u, "fortune.remove", event.id)
    if not db.scalar(
        text("SELECT EXISTS(SELECT FROM fortunes WHERE event_id=:e)"), {"e": e}
    ):
        db.execute(
            text(
                "UPDATE events SET starts_at=NULL, status='collecting', model_revision='unprepared' WHERE id=:e"
            ),
            {"e": e},
        )
    return changed(db, event, u)


@router.get("/events/{e}/catalog")
def catalog(e: UUID, db: DB, user: User) -> list[CatalogItem]:
    event = readable(db, e, user["id"])
    if event["read_only"]:
        conflict("Баницата вече е прибрана.")
    return rows(
        db,
        """SELECT b.id,b.display_text,
        EXISTS(SELECT FROM fortunes f WHERE f.event_id=:e
               AND (f.builtin_id=b.id OR f.normalized_key=b.normalized_key)
        UNION ALL SELECT FROM fortune_proposals p WHERE p.event_id=:e
               AND (:owner OR p.user_id=:u)
               AND (p.builtin_id=b.id OR p.normalized_key=b.normalized_key)) AS added
        FROM builtin_fortunes b WHERE b.active ORDER BY b.display_text,b.id""",
        e=e,
        u=user["id"],
        owner=event["is_owner"],
    )


def insert_catalog(db, event, ids, *, proposer=None, approved=None):
    # The event row is already locked. Lock selected entries through commit so
    # a concurrent catalog refresh cannot change the approved text or reader input.
    selected = rows(
        db,
        """SELECT b.id,b.display_text,b.spoken_text,b.normalized_key FROM builtin_fortunes b
        WHERE b.active AND b.id=ANY(CAST(:ids AS uuid[]))
        AND NOT EXISTS(SELECT FROM fortunes f WHERE f.event_id=:e
                       AND (f.builtin_id=b.id OR f.normalized_key=b.normalized_key))
        AND NOT EXISTS(SELECT FROM fortune_proposals p WHERE p.event_id=:e
                       AND (p.builtin_id=b.id OR p.normalized_key=b.normalized_key))
        ORDER BY b.id FOR SHARE OF b""",
        e=event.id,
        ids=ids,
    )
    if len(selected) != len(ids) or (
        approved is not None
        and (
            selected[0].display_text != approved.display_text
            or selected[0].spoken_text != approved.spoken_text
        )
    ):
        conflict(
            "Избран късмет вече е добавен или не е наличен. Обнови избора.",
            "catalog_changed",
        )
    statement = (
        """INSERT INTO fortune_proposals(event_id,group_id,user_id,builtin_id,display_text,spoken_text,normalized_key)
           VALUES(:e,:g,:u,:id,:display_text,:spoken_text,:normalized_key)"""
        if proposer is not None
        else """INSERT INTO fortunes(event_id,group_id,builtin_id,display_text,spoken_text,normalized_key)
           VALUES(:e,:g,:id,:display_text,:spoken_text,:normalized_key)"""
    )
    db.execute(
        text(statement),
        [
            {**entry, "e": event.id, "g": event.group_id, "u": proposer}
            for entry in selected
        ],
    )


@router.post("/events/{e}/fill-builtin", response_model=Filled)
def fill(e: UUID, data: Fill, db: DB, user: User):
    u = user["id"]
    event, role = locked(db, e, u, ADDING, data)
    review = checked_approval(event, role, data)
    size = len(data.builtin_ids)
    if len(set(data.builtin_ids)) != size:
        fail(422, "duplicate", "Избери всеки късмет само веднъж.")
    reserve(db, event, size)
    if review:
        reserve_proposals(db, e, size)
        insert_catalog(db, event, data.builtin_ids, proposer=u)
        return {**changed(db, event, u), "added": 0, "proposed": size}
    insert_catalog(db, event, data.builtin_ids)
    return {**finish_addition(db, event, u), "added": size, "proposed": 0}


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
        check_voice(db, event.voice_id, event.audio_mode)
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
    event, _ = locked(db, e, u, {"collecting"}, data, owner=True)
    validate_event(db, event)
    sync_size(db, event)
    status = "ready"
    if event.audio_mode == "required":
        db.execute(
            text(
                "UPDATE events SET status='preparing',model_revision=:model WHERE id=:e"
            ),
            {"e": e, "model": MODEL_REVISION},
        )
        if not audio_queue.enqueue(db, e):
            status = "preparing"
            response.status_code = 202
    return changed(db, event, u, status=status)


@router.post("/events/{e}/text-only", response_model=Event)
def text_only(e: UUID, data: Action, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"preparing", "ready", "open"}, data, owner=True)
    audio_queue.invalidate(db, e)
    db.execute(
        text(
            "UPDATE events SET audio_mode='text_only',model_revision='unprepared' WHERE id=:e"
        ),
        {"e": e},
    )
    return changed(db, event, u, status="open" if event.status == "open" else "ready")


@router.post("/events/{e}/publish", response_model=Event)
def publish(e: UUID, data: Publish, db: DB, user: User):
    u = user["id"]
    event, _ = locked(db, e, u, {"ready"}, data, owner=True)
    validate_event(db, event)
    if event.audio_mode == "required":
        if not audio_queue.ready(db, e):
            conflict("Изчакай да озвучим всички късмети.", "audio_pending")
    now = db.scalar(text("SELECT clock_timestamp()"))
    if now >= event.ends_at:
        conflict("Баницата вече е прибрана.")
    db.execute(
        text("UPDATE events SET starts_at=:now WHERE id=:e"), {"e": e, "now": now}
    )
    return changed(db, event, u, status="open")


def close_event(db, e: UUID, u: UUID, data: Action):
    """Revoke access and queue private objects atomically via the close_audio trigger."""
    event, _ = locked(db, e, u, {"scheduled", "open"}, data, owner=True)
    when = min(event.ends_at, db.scalar(text("SELECT clock_timestamp()")))
    db.execute(
        text("""UPDATE events SET status='closed',closed_at=:when,purge_after=CAST(:when AS timestamptz)+interval '2160 hours'
        WHERE id=:e"""),
        {"e": e, "when": when},
    )
    audit(db, event.group_id, u, "event.close", event.id)
    return changed(db, event, u)


@router.post("/events/{e}/close", response_model=Event)
def close(e: UUID, data: Action, db: DB, user: User, background: BackgroundTasks):
    result = close_event(db, e, user["id"], data)
    if result.audio_mode == "required":
        # The function-scoped DB dependency commits before Starlette runs tasks.
        background.add_task(drain_after_close)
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
