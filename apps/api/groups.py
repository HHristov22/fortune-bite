"""Private groups. Group mutations serialize before checking invitations or membership."""

import hmac
import os
import secrets
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from core import DB, User, fail, limit
from inbox_stream import inbox_events
from inputs import CatalogPick, Input, ManualFortune, manual_values
from occasion import AudioMode, WriterMode, calendar_day, default_last_day, end_of_day
from ownership import pass_ownership
from stock import STOCK_SQL

router = APIRouter(tags=["groups"])
Voice = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Kind = Literal["family", "friends", "community"]
Role = Literal["owner", "member"]
RoleLabel = Literal["Чорбаджия", "Чорбаджийка", "Гост", "Гостенка"]
ROLE_LABEL_SQL = """CASE WHEN m.role='owner'
    THEN CASE WHEN u.gender='female' THEN 'Чорбаджийка' ELSE 'Чорбаджия' END
    ELSE CASE WHEN u.gender='female' THEN 'Гостенка' ELSE 'Гост' END END AS role_label"""
Name = Annotated[str, Field(min_length=1, max_length=100)]


class Settings(Input):
    name: Name
    kind: Kind = "family"
    default_voice_id: Voice = "lora"


class CatalogPreview(CatalogPick):
    display_text: str


class SuggestionRequest(Input):
    exclude: list[UUID] = Field(default_factory=list, max_length=200)


class NewTable(Settings):
    fortunes: list[ManualFortune | CatalogPick] = Field(
        default_factory=list, max_length=200
    )
    ends_on: date = Field(default_factory=default_last_day)
    audio_mode: AudioMode = "required"
    writer_mode: WriterMode = "review"

    validate_day = field_validator("ends_on", mode="before")(calendar_day)


class EditSettings(Input):
    name: Name | None = None
    kind: Kind | None = None


class NearestEvent(BaseModel):
    id: UUID
    title: str
    starts_at: datetime
    status: Literal["open", "scheduled"]
    total: int
    remaining: int
    pending: int
    failed: int


class GroupIdentity(BaseModel):
    username: str
    first_name: str
    last_name: str
    avatar_id: int = Field(ge=1, le=20)


class DrawCount(GroupIdentity):
    draw_count: int


class Group(Settings):
    event_id: UUID | None
    occasion_status: str | None
    has_legacy: bool
    nearest_event: NearestEvent | None
    id: UUID
    role: Role
    role_label: RoleLabel


class ArchivedGroup(BaseModel):
    id: UUID
    name: str
    archived_at: datetime


class NewGroup(Group):
    event_id: UUID
    code: str


class Join(Input):
    code: str = Field(min_length=1, max_length=128)


class Joined(BaseModel):
    group_id: UUID
    status: Literal["active"] = "active"


class NewCode(Input):
    pass


class Issued(BaseModel):
    id: UUID
    code: str


class CodeInfo(BaseModel):
    id: UUID
    created_by: str
    expires_at: datetime


class Member(GroupIdentity):
    id: UUID
    role: Role
    role_label: RoleLabel


class Removal(Input):
    action: Literal["remove"]


class Recipient(Input):
    username: str = Field(pattern=r"^@?[A-Za-z]{3}[0-9]{4}$")


class Outgoing(BaseModel):
    id: UUID
    username: str
    expires_at: datetime


class Incoming(BaseModel):
    id: UUID
    group_id: UUID
    group_name: str
    invited_by: str
    expires_at: datetime


def one(db: Session, statement: str, **params):
    return db.execute(text(statement), params).mappings().one_or_none()


def rows(db: Session, statement: str, **params):
    return db.execute(text(statement), params).mappings().all()


def missing():
    fail(404, "not_found", "Не намираме търсеното. Обнови страницата и опитай отново.")


def forbidden():
    fail(403, "forbidden", "Нямаш права за това действие.")


def require_enabled_user(db, u):
    if not one(
        db, "SELECT id FROM users WHERE id=:u AND disabled_at IS NULL FOR SHARE", u=u
    ):
        missing()


def lock_group(db, g):
    if not one(
        db,
        "SELECT id FROM groups WHERE id=:g AND archived_at IS NULL FOR NO KEY UPDATE",
        g=g,
    ):
        missing()


def membership(db, g, u, *, host=False, lock=False):
    if lock:
        lock_group(db, g)
    member = one(
        db,
        """SELECT role FROM memberships m JOIN groups g ON g.id=m.group_id
        JOIN users u ON u.id=m.user_id WHERE m.group_id=:g AND m.user_id=:u
        AND m.status='active' AND g.archived_at IS NULL AND u.disabled_at IS NULL
        FOR SHARE OF m,u""",
        g=g,
        u=u,
    )
    if not member:
        missing()
    if host and member.role != "owner":
        forbidden()
    return "owner" if member.role == "owner" else "member"


def audit(db, g, u, action, event=None):
    db.execute(
        text("""INSERT INTO audit_log(group_id,actor_id,action,event_id)
        VALUES(:g,:u,:action,:event)"""),
        {"g": g, "u": u, "action": action, "event": event},
    )


def digest(code):
    return hmac.digest(os.environ["INVITE_PEPPER"].encode(), code.encode(), "sha256")


def issue(db, g, u):
    code = "".join(
        secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10)
    )
    issued = one(
        db,
        """INSERT INTO invites(group_id,created_by,code_digest)
        VALUES(:g,:u,:digest)
        RETURNING id""",
        g=g,
        u=u,
        digest=digest(code),
    )
    audit(db, g, u, "code.issue")
    return Issued(id=issued.id, code=code)


INBOX = """SELECT p.id,p.group_id,g.name AS group_name,s.username AS invited_by,p.expires_at
    FROM personal_invites p JOIN groups g ON g.id=p.group_id
    JOIN memberships m ON m.group_id=p.group_id AND m.user_id=p.invited_by
    JOIN users s ON s.id=p.invited_by
    WHERE p.user_id=:u AND p.status='pending' AND p.expires_at>clock_timestamp()
    AND g.archived_at IS NULL AND m.status='active' AND s.disabled_at IS NULL"""
# Show the same occasion on the dashboard, table and default portion counter.
OCCASION_ORDER = """CASE
    WHEN e.status IN ('open','scheduled') AND e.ends_at>now() AND e.starts_at<=now() THEN 0
    WHEN e.status='scheduled' AND e.starts_at>now() THEN 1
    ELSE 2 END,
    abs(extract(epoch from coalesce(e.starts_at,e.created_at)-now())),e.id"""
MY_GROUPS = f"""SELECT g.id,g.name,g.kind,
    g.default_voice_id,m.role,{ROLE_LABEL_SQL},b.id AS event_id,
    CASE WHEN b.ends_at<=now() THEN 'closed' ELSE b.status END AS occasion_status,
    EXISTS(SELECT FROM events x WHERE x.group_id=g.id AND x.legacy_extra) AS has_legacy,
    (SELECT json_build_object('id',e.id,'title',e.title,'starts_at',e.starts_at,
        'total',s.total,'remaining',s.remaining,'pending',s.pending,'failed',s.failed,
        'status',CASE WHEN e.starts_at<=now() THEN 'open' ELSE 'scheduled' END)
     FROM events e
     CROSS JOIN LATERAL ({STOCK_SQL}) s
     WHERE e.group_id=g.id AND e.status IN ('open','scheduled') AND e.ends_at>now()
       AND e.starts_at IS NOT NULL
     ORDER BY {OCCASION_ORDER} LIMIT 1
    ) AS nearest_event
    FROM groups g JOIN memberships m ON m.group_id=g.id JOIN users u ON u.id=m.user_id
    LEFT JOIN events b ON b.group_id=g.id AND NOT b.legacy_extra
      AND (b.status NOT IN ('closed','scheduled','open') OR coalesce(b.purge_after,b.ends_at+interval '2160 hours')>now())
    WHERE m.user_id=:u AND m.status='active' AND u.disabled_at IS NULL AND g.archived_at IS NULL"""


@router.get("/groups", response_model=list[Group])
def list_groups(db: DB, user: User):
    return rows(db, MY_GROUPS + " ORDER BY g.created_at DESC", u=user["id"])


@router.get("/groups/archived", response_model=list[ArchivedGroup])
def archived_groups(db: DB, user: User):
    return rows(
        db,
        """SELECT g.id,g.name,g.archived_at FROM groups g JOIN memberships m ON m.group_id=g.id
        JOIN users u ON u.id=m.user_id WHERE m.user_id=:u AND m.status='active'
        AND m.role='owner' AND u.disabled_at IS NULL
        AND g.archived_at IS NOT NULL ORDER BY g.archived_at DESC""",
        u=user["id"],
    )


def require_delete_owner(db, g, u, *, lock=False):
    # Include previously archived tables, which regular membership lookup hides.
    member = one(
        db,
        """SELECT m.role FROM memberships m JOIN users u ON u.id=m.user_id
        WHERE m.group_id=:g AND m.user_id=:u AND m.status='active'
          AND u.disabled_at IS NULL"""
        + (" FOR SHARE OF m,u" if lock else ""),
        g=g,
        u=u,
    )
    if not member:
        missing()
    if member.role != "owner":
        forbidden()


@router.delete("/groups/{g}", status_code=204)
def delete_group(g: UUID, db: DB, user: User):
    # Check before taking locks, then recheck in case ownership changed.
    require_delete_owner(db, g, user["id"])
    # Draws and audio finalization lock the occasion first. Include legacy
    # occasions in stable order, then serialize with departures and invitations.
    db.execute(
        text("SELECT id FROM events WHERE group_id=:g ORDER BY id FOR UPDATE"),
        {"g": g},
    ).all()
    if not one(db, "SELECT id FROM groups WHERE id=:g FOR UPDATE", g=g):
        missing()
    require_delete_owner(db, g, user["id"], lock=True)

    # Delete whole events before memberships. Their triggers preserve received
    # fortunes and queue object deletion while cascades clear draws and jobs.
    for table in ("audit_log", "events", "personal_invites", "invites", "memberships"):
        db.execute(text(f"DELETE FROM {table} WHERE group_id=:g"), {"g": g})
    db.execute(text("DELETE FROM groups WHERE id=:g"), {"g": g})


@router.get("/groups/{g}", response_model=Group)
def get_group(g: UUID, db: DB, user: User):
    group = one(db, MY_GROUPS + " AND g.id=:g", g=g, u=user["id"])
    if not group:
        missing()
    return group


COUNTABLE = """e.group_id=:g AND e.status IN ('open','scheduled','closed')
    AND coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp()"""


@router.get("/groups/{g}/counts", response_model=list[DrawCount])
def draw_counts(g: UUID, db: DB, user: User, event_id: UUID | None = None):
    membership(db, g, user["id"])
    # Resolve one occasion even for clients that omit the selector.
    occasion = one(
        db,
        f"""SELECT e.id FROM events e WHERE {COUNTABLE}
        AND (CAST(:event AS uuid) IS NULL OR e.id=:event)
        ORDER BY {OCCASION_ORDER} LIMIT 1""",
        g=g,
        event=event_id,
    )
    if event_id and not occasion:
        missing()
    return rows(
        db,
        """SELECT u.username,u.first_name,u.last_name,u.avatar_id,coalesce(t.draw_count,0) AS draw_count
        FROM memberships m JOIN users u ON u.id=m.user_id
        LEFT JOIN (
            SELECT d.user_id,count(*) AS draw_count FROM draws d
            WHERE d.event_id=:event GROUP BY d.user_id
        ) t ON t.user_id=m.user_id
        WHERE m.group_id=:g AND m.status='active' AND u.disabled_at IS NULL
        ORDER BY u.username""",
        g=g,
        event=occasion.id if occasion else None,
    )


def check_voice(db, voice):
    if not one(db, "SELECT id FROM voices WHERE id=:voice AND active", voice=voice):
        fail(422, "invalid_voice", "Избери от списъка кой да чете късметите.")


@router.post("/catalog/suggestion", response_model=CatalogPreview)
def suggest_fortune(data: SuggestionRequest, db: DB, user: User):
    limit(db, f"catalog:{user['id']}", 240, 60)
    choice = one(
        db,
        """SELECT id AS builtin_id,display_text FROM builtin_fortunes
        WHERE active AND NOT (id=ANY(CAST(:skip AS uuid[])))
        ORDER BY random() LIMIT 1""",
        skip=data.exclude,
    )
    if not choice:
        fail(
            409,
            "catalog_shortage",
            "Няма други късмети в каталога. Напиши свой късмет.",
        )
    return choice


def insert_initial_fortunes(db, data: NewTable, group_id, event_id, author):
    # Re-read trusted catalog contents in the creation transaction. A preview
    # never confers attribution or permission to supply the catalog text.
    ids = [f.builtin_id for f in data.fortunes if isinstance(f, CatalogPick)]
    catalog = (
        {
            row.id: row
            for row in rows(
                db,
                """SELECT id,display_text,spoken_text,normalized_key
        FROM builtin_fortunes WHERE active AND id=ANY(:ids) FOR SHARE""",
                ids=ids,
            )
        }
        if ids
        else {}
    )
    seen = set()
    entries = []
    for number, item in enumerate(data.fortunes, 1):
        if isinstance(item, CatalogPick):
            record = catalog.get(item.builtin_id)
            if not record:
                fail(
                    422,
                    "invalid_builtin",
                    f"Късмет №{number} вече не е в каталога. Избери друг.",
                )
            values = dict(
                display=record.display_text,
                spoken=record.spoken_text,
                key=record.normalized_key,
            )
            source = dict(author=None, builtin=record.id)
        else:
            values = manual_values(item, data.audio_mode)
            source = dict(author=author, builtin=None)
        if values["key"] in seen:
            fail(
                409,
                "duplicate",
                f"Късмет №{number} се повтаря. Промени го или го премахни.",
            )
        seen.add(values["key"])
        entries.append(dict(g=group_id, e=event_id, **values, **source))
    db.execute(
        text("""INSERT INTO fortunes
        (group_id,event_id,author_id,builtin_id,display_text,spoken_text,normalized_key)
        VALUES(:g,:e,:author,:builtin,:display,:spoken,:key)"""),
        entries,
    )


@router.post("/groups", status_code=201, response_model=NewGroup)
def create_group(data: NewTable, db: DB, user: User):
    u = user["id"]
    limit(db, f"group:{u}", 30, 3600)
    limit(db, f"invite:{u}", 15, 60)
    require_enabled_user(db, u)
    check_voice(db, data.default_voice_id)
    deadline = end_of_day(data.ends_on)
    if deadline <= db.scalar(text("SELECT clock_timestamp()")):
        fail(422, "invalid_end", "Избери днешна или бъдеща дата.")
    settings = data.model_dump(exclude={"fortunes"})
    g = one(
        db,
        """INSERT INTO groups(name,kind,default_voice_id)
        VALUES(:name,:kind,:default_voice_id)
        RETURNING id""",
        **settings,
    ).id
    db.execute(
        text("INSERT INTO memberships(group_id,user_id,role) VALUES(:g,:u,'owner')"),
        {"g": g, "u": u},
    )
    event_id = db.scalar(
        text("""INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,status,ends_at,audio_mode,writer_mode)
        VALUES(:g,:u,:name,:size,:default_voice_id,'unprepared','collecting',:deadline,:audio_mode,:writer_mode) RETURNING id"""),
        dict(g=g, u=u, size=max(1, len(data.fortunes)), deadline=deadline, **settings),
    )
    if data.fortunes:
        insert_initial_fortunes(db, data, g, event_id, u)
    code = issue(db, g, u)
    return {**get_group(g, db, user), "code": code.code}


@router.patch("/groups/{g}", response_model=Group)
def update_group(g: UUID, data: EditSettings, db: DB, user: User):
    if data.name:
        # Same lock order as deletion. Check access before taking an event lock.
        if not one(
            db,
            """SELECT user_id FROM memberships WHERE group_id=:g AND user_id=:u AND status='active'""",
            g=g,
            u=user["id"],
        ):
            missing()
        one(
            db,
            "SELECT id FROM events WHERE group_id=:g AND NOT legacy_extra FOR UPDATE",
            g=g,
        )
    membership(db, g, user["id"], lock=True)
    db.execute(
        text(
            """UPDATE groups SET name=coalesce(:name,name),kind=coalesce(:kind,kind) WHERE id=:g"""
        ),
        dict(g=g, **data.model_dump()),
    )
    if data.name:
        db.execute(
            text("""UPDATE events SET title=:name,version=version+1
            WHERE group_id=:g AND NOT legacy_extra AND title<>:name
              AND status<>'closed' AND (ends_at IS NULL OR ends_at>clock_timestamp())"""),
            dict(g=g, name=data.name),
        )
    return get_group(g, db, user)


@router.post("/groups/{g}/codes", status_code=201)
def create_code(g: UUID, db: DB, user: User, data: NewCode | None = None) -> Issued:
    limit(db, f"invite:{user['id']}", 15, 60)
    membership(db, g, user["id"], lock=True)
    return issue(db, g, user["id"])


@router.get("/groups/{g}/codes", response_model=list[CodeInfo])
def list_codes(g: UUID, db: DB, user: User):
    membership(db, g, user["id"])
    return rows(
        db,
        """SELECT i.id, u.username AS created_by, i.expires_at
        FROM invites i JOIN users u ON u.id=i.created_by
        WHERE i.group_id=:g AND i.revoked_at IS NULL AND i.expires_at>clock_timestamp()
        AND (i.max_uses IS NULL OR i.uses<i.max_uses)
        ORDER BY i.created_at DESC""",
        g=g,
    )


@router.delete("/groups/{g}/codes/{i}", status_code=204)
def revoke_code(g: UUID, i: UUID, db: DB, user: User):
    membership(db, g, user["id"], lock=True)
    if not one(
        db,
        """UPDATE invites SET revoked_at=clock_timestamp()
        WHERE group_id=:g AND id=:i AND revoked_at IS NULL
          RETURNING id""",
        g=g,
        i=i,
    ):
        missing()
    audit(db, g, user["id"], "code.revoke")


def activate(db, g, u):
    require_enabled_user(db, u)
    return one(
        db,
        """INSERT INTO memberships(group_id,user_id) VALUES(:g,:u)
        ON CONFLICT(group_id,user_id) DO UPDATE SET status='active',role='member',updated_at=clock_timestamp()
        WHERE memberships.status='removed' RETURNING user_id""",
        g=g,
        u=u,
    )


def invalid_code():
    fail(409, "invalid_code", "Провери кода или поискай нов от някого на трапезата.")


@router.post("/groups/join")
def join(data: Join, db: DB, user: User) -> Joined:
    u = user["id"]
    limit(db, f"join:{u}", 30, 600)
    key = digest(data.code.upper() if len(data.code) == 10 else data.code)
    found = one(db, "SELECT group_id FROM invites WHERE code_digest=:key", key=key)
    if not found:
        invalid_code()
    g = found.group_id
    lock_group(db, g)
    code = one(
        db,
        """SELECT id,max_uses,uses FROM invites WHERE group_id=:g AND code_digest=:key
        AND revoked_at IS NULL AND expires_at>clock_timestamp()
        AND NOT EXISTS (SELECT FROM memberships m WHERE m.group_id=:g AND m.user_id=:u
            AND m.status='removed' AND m.updated_at>=invites.created_at) FOR UPDATE""",
        g=g,
        u=u,
        key=key,
    )
    if not code:
        invalid_code()
    if activate(db, g, u):
        if code.max_uses is not None and code.uses >= code.max_uses:
            invalid_code()
        db.execute(text("UPDATE invites SET uses=uses+1 WHERE id=:i"), {"i": code.id})
        audit(db, g, u, "code.join")
    db.execute(
        text("""UPDATE personal_invites SET status='revoked'
        WHERE group_id=:g AND user_id=:u AND status='pending'"""),
        {"g": g, "u": u},
    )
    return Joined(group_id=g)


@router.get("/groups/{g}/members", response_model=list[Member])
def members(g: UUID, db: DB, user: User):
    membership(db, g, user["id"])
    return rows(
        db,
        f"""SELECT u.id,u.username,u.first_name,u.last_name,u.avatar_id,m.role,{ROLE_LABEL_SQL} FROM memberships m JOIN users u ON u.id=m.user_id
        WHERE group_id=:g AND status='active' AND disabled_at IS NULL ORDER BY m.created_at,u.id""",
        g=g,
    )


def deactivate_member(db, g, u):
    """Keep the membership for historical draws. The caller holds the group lock."""
    params = {"g": g, "u": u}
    db.execute(
        text("""UPDATE memberships SET status='removed',role='member',updated_at=clock_timestamp()
            WHERE group_id=:g AND user_id=:u"""),
        params,
    )
    db.execute(
        text("DELETE FROM fortune_proposals WHERE group_id=:g AND user_id=:u"),
        params,
    )
    db.execute(
        text("""UPDATE invites SET revoked_at=clock_timestamp()
            WHERE group_id=:g AND created_by=:u AND revoked_at IS NULL"""),
        params,
    )
    db.execute(
        text("""UPDATE personal_invites SET status='revoked' WHERE group_id=:g
            AND (invited_by=:u OR user_id=:u) AND status='pending'"""),
        params,
    )


@router.delete("/groups/{g}/membership", status_code=204)
def leave_group(g: UUID, db: DB, user: User):
    u = user["id"]
    if membership(db, g, u, lock=True) == "owner":
        pass_ownership(db, g, u)
    deactivate_member(db, g, u)
    audit(db, g, u, "member.leave")


@router.patch("/groups/{g}/members/{u}", status_code=204)
def remove_member(g: UUID, u: UUID, data: Removal, db: DB, user: User):
    membership(db, g, user["id"], host=True, lock=True)
    if membership(db, g, u) == "owner":
        forbidden()
    deactivate_member(db, g, u)
    audit(db, g, user["id"], "member.remove")


@router.post("/groups/{g}/invitations", status_code=201, response_model=Outgoing)
def invite(g: UUID, data: Recipient, db: DB, user: User):
    u = user["id"]
    limit(db, f"invite:{u}", 15, 60)
    limit(db, f"recipient:{u}:{data.username.removeprefix('@').lower()}", 6, 600)
    membership(db, g, u, lock=True)
    target = one(
        db,
        """SELECT id,username FROM users WHERE username=:name AND disabled_at IS NULL
        AND id<>:u AND NOT EXISTS(SELECT 1 FROM memberships WHERE group_id=:g
        AND user_id=users.id AND status='active')""",
        name=data.username.removeprefix("@").lower(),
        g=g,
        u=u,
    )
    message = "Не успяхме да изпратим поканата. Провери потребителското име и списъка с изпратени покани."
    if not target:
        fail(409, "invite_unavailable", message)
    db.execute(
        text("""UPDATE personal_invites SET status='expired' WHERE group_id=:g AND user_id=:t
        AND status='pending' AND expires_at<=clock_timestamp()"""),
        {"g": g, "t": target.id},
    )
    invitation = one(
        db,
        """INSERT INTO personal_invites(group_id,user_id,invited_by)
        VALUES(:g,:t,:u) ON CONFLICT DO NOTHING
        RETURNING id,expires_at""",
        g=g,
        t=target.id,
        u=u,
    )
    if not invitation:
        fail(409, "invite_unavailable", message)
    audit(db, g, u, "invitation.send")
    return {**invitation, "username": target.username}


@router.get("/invitations", response_model=list[Incoming])
def inbox(db: DB, user: User):
    return rows(db, INBOX + " ORDER BY p.created_at DESC", u=user["id"])


@router.get(
    "/invitations/stream",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Refresh the signed-in user's inbox on each sync event.",
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        }
    },
)
async def invitation_stream(user: User):
    return StreamingResponse(
        inbox_events(str(user["id"])),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "private, no-store"},
    )


@router.get("/groups/{g}/invitations", response_model=list[Outgoing])
def sent(g: UUID, db: DB, user: User):
    membership(db, g, user["id"])
    return rows(
        db,
        """SELECT p.id,u.username,p.expires_at FROM personal_invites p JOIN users u ON u.id=p.user_id
        WHERE p.group_id=:g AND p.invited_by=:u AND p.status='pending'
        AND p.expires_at>clock_timestamp() ORDER BY p.created_at DESC""",
        g=g,
        u=user["id"],
    )


@router.delete("/groups/{g}/invitations/{i}", status_code=204)
def revoke_invitation(g: UUID, i: UUID, db: DB, user: User):
    membership(db, g, user["id"], lock=True)
    if not one(
        db,
        """UPDATE personal_invites SET status='revoked' WHERE id=:i AND group_id=:g
        AND status='pending' AND invited_by=:u RETURNING id""",
        i=i,
        u=user["id"],
        g=g,
    ):
        missing()
    audit(db, g, user["id"], "invitation.revoke")


def respond(db, i, u, accept):
    found = one(
        db, "SELECT group_id FROM personal_invites WHERE id=:i AND user_id=:u", i=i, u=u
    )
    if not found:
        missing()
    g = found.group_id
    lock_group(db, g)
    invitation = one(
        db,
        """SELECT invited_by FROM personal_invites WHERE id=:i AND group_id=:g
        AND user_id=:u AND status='pending' AND expires_at>clock_timestamp() FOR UPDATE""",
        i=i,
        g=g,
        u=u,
    )
    if not invitation:
        fail(409, "invite_closed", "Тази покана вече не важи.")
    if accept:
        membership(db, g, invitation.invited_by)
        activate(db, g, u)
    status = "accepted" if accept else "declined"
    db.execute(
        text("UPDATE personal_invites SET status=:status WHERE id=:i"),
        {"i": i, "status": status},
    )
    if accept:
        audit(db, g, u, "invitation.accepted")
    return g


@router.post("/invitations/{i}/accept")
def accept_invitation(i: UUID, db: DB, user: User) -> Joined:
    return Joined(group_id=respond(db, i, user["id"], True))


@router.post("/invitations/{i}/decline", status_code=204)
def decline_invitation(i: UUID, db: DB, user: User):
    respond(db, i, user["id"], False)


class AudioOverview(BaseModel):
    ready: int
    pending: int
    failed: int
    voices: int
    synced: datetime | None


@router.get("/groups/{g}/audio-status")
def audio_overview(g: UUID, db: DB, user: User) -> AudioOverview:
    membership(db, g, user["id"])
    return one(
        db,
        """select count(*) filter(where a.status='ready') ready,
    count(*) filter(where a.status='pending') pending,
    count(*) filter(where a.status='failed') failed,
    (select count(*) from voices where active) voices,
    (select max(last_seen_at) from voices where active) synced
    from events e join audio_assets a on a.event_id=e.id where e.group_id=:g and e.status<>'closed'
    and (e.ends_at is null or e.ends_at>now())""",
        g=g,
    )
