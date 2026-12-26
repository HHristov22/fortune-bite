"""Private groups. Group mutations serialize before checking invitations or membership."""

import hmac
import os
import secrets
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from core import DB, User, fail, limit
from stock import STOCK_SQL

router = APIRouter(tags=["groups"])
Voice = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Mode = Literal["manual", "builtin", "mixed"]
Kind = Literal["family", "friends", "community"]
Role = Literal["owner", "admin", "member"]
Target = Annotated[int, Field(strict=True, ge=1, le=200)]
Name = Annotated[str, Field(min_length=1, max_length=100)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="after")
    def no_nul(self):
        if any(isinstance(v, str) and "\x00" in v for v in vars(self).values()):
            raise ValueError("Invalid character")
        return self


class Settings(Input):
    name: Name
    kind: Kind = "family"
    default_target_count: Target = 12
    default_source_mode: Mode = "mixed"
    default_voice_id: Voice = "lora"


class EditSettings(Input):
    name: Name | None = None
    kind: Kind | None = None
    default_target_count: Target | None = None
    default_source_mode: Mode | None = None
    default_voice_id: Voice | None = None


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
    nearest_event: NearestEvent | None
    id: UUID
    role: Role
    invitation_count: int


class ArchivedGroup(BaseModel):
    id: UUID
    name: str
    archived_at: datetime


class NewGroup(Group):
    code: str


class Join(Input):
    code: str = Field(min_length=1, max_length=128)


class Joined(BaseModel):
    group_id: UUID
    status: Literal["active"] = "active"


class NewCode(Input):
    expires_in_days: int = Field(default=7, ge=1, le=90, strict=True)
    max_uses: int | None = Field(default=None, ge=1, le=10000, strict=True)


class Issued(BaseModel):
    id: UUID
    code: str


class CodeInfo(BaseModel):
    id: UUID
    expires_at: datetime
    uses: int
    max_uses: int | None
    revoked_at: datetime | None


class Member(GroupIdentity):
    id: UUID
    role: Role


class RoleChange(Input):
    action: Literal["promote", "demote", "remove", "transfer"]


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
    if host and member.role == "member":
        forbidden()
    return member.role


def audit(db, g, u, action, event=None):
    db.execute(
        text("""INSERT INTO audit_log(group_id,actor_id,action,event_id)
        VALUES(:g,:u,:action,:event)"""),
        {"g": g, "u": u, "action": action, "event": event},
    )


def digest(code):
    return hmac.digest(os.environ["INVITE_PEPPER"].encode(), code.encode(), "sha256")


def issue(db, g, u, options):
    code = "".join(
        secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10)
    )
    issued = one(
        db,
        """INSERT INTO invites(group_id,created_by,code_digest,expires_at,max_uses)
        VALUES(:g,:u,:digest,clock_timestamp()+make_interval(days=>:days),:uses)
        RETURNING id""",
        g=g,
        u=u,
        digest=digest(code),
        days=options.expires_in_days,
        uses=options.max_uses,
    )
    audit(db, g, u, "code.issue")
    return Issued(id=issued.id, code=code)


INBOX = """SELECT p.id,p.group_id,g.name AS group_name,s.username AS invited_by,p.expires_at
    FROM personal_invites p JOIN groups g ON g.id=p.group_id
    JOIN memberships m ON m.group_id=p.group_id AND m.user_id=p.invited_by
    JOIN users s ON s.id=p.invited_by
    WHERE p.user_id=:u AND p.status='pending' AND p.expires_at>clock_timestamp()
    AND g.archived_at IS NULL AND m.status='active' AND s.disabled_at IS NULL"""
MY_GROUPS = f"""SELECT g.id,g.name,g.kind,g.default_target_count,g.default_source_mode,
    g.default_voice_id,m.role,(SELECT count(*) FROM ({INBOX}) inbox) AS invitation_count,
    (SELECT json_build_object('id',e.id,'title',e.title,'starts_at',e.starts_at,
        'total',s.total,'remaining',s.remaining,'pending',s.pending,'failed',s.failed,
        'status',CASE WHEN e.starts_at<=now() THEN 'open' ELSE 'scheduled' END)
     FROM events e
     CROSS JOIN LATERAL ({STOCK_SQL}) s
     WHERE e.group_id=g.id AND e.status IN ('open','scheduled') AND e.ends_at>now()
       AND e.starts_at IS NOT NULL
     ORDER BY (e.starts_at>now()),abs(extract(epoch from e.starts_at-now())),e.id LIMIT 1
    ) AS nearest_event
    FROM groups g JOIN memberships m ON m.group_id=g.id
    WHERE m.user_id=:u AND m.status='active' AND g.archived_at IS NULL"""


@router.get("/groups", response_model=list[Group])
def list_groups(db: DB, user: User):
    return rows(db, MY_GROUPS + " ORDER BY g.created_at DESC", u=user["id"])


@router.get("/groups/archived", response_model=list[ArchivedGroup])
def archived_groups(db: DB, user: User):
    return rows(
        db,
        """SELECT g.id,g.name,g.archived_at FROM groups g JOIN memberships m ON m.group_id=g.id
        WHERE m.user_id=:u AND m.role='owner' AND m.status='active'
        AND g.archived_at IS NOT NULL ORDER BY g.archived_at DESC""",
        u=user["id"],
    )


@router.post("/groups/{g}/archive", status_code=204)
def archive(g: UUID, db: DB, user: User):
    u = user["id"]
    if membership(db, g, u, lock=True) != "owner":
        forbidden()
    db.execute(
        text("UPDATE groups SET archived_at=clock_timestamp() WHERE id=:g"), {"g": g}
    )
    db.execute(
        text(
            "UPDATE invites SET revoked_at=clock_timestamp() WHERE group_id=:g AND revoked_at IS NULL"
        ),
        {"g": g},
    )
    db.execute(
        text(
            "UPDATE personal_invites SET status='revoked' WHERE group_id=:g AND status='pending'"
        ),
        {"g": g},
    )
    audit(db, g, u, "group.archive")


@router.post("/groups/{g}/restore", status_code=204)
def restore(g: UUID, db: DB, user: User):
    u = user["id"]
    if not one(
        db,
        """SELECT id FROM groups WHERE id=:g AND archived_at IS NOT NULL FOR NO KEY UPDATE""",
        g=g,
    ):
        missing()
    if not one(
        db,
        """SELECT m.user_id FROM memberships m JOIN users u ON u.id=m.user_id
         WHERE m.group_id=:g AND m.user_id=:u AND m.status='active' AND m.role='owner'
         AND u.disabled_at IS NULL FOR SHARE OF m,u""",
        g=g,
        u=u,
    ):
        missing()
    db.execute(text("UPDATE groups SET archived_at=NULL WHERE id=:g"), {"g": g})
    audit(db, g, u, "group.restore")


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
    params = dict(g=g, event=event_id)
    if event_id and not one(
        db, f"SELECT e.id FROM events e WHERE e.id=:event AND {COUNTABLE}", **params
    ):
        missing()
    return rows(
        db,
        f"""SELECT u.username,u.first_name,u.last_name,u.avatar_id,coalesce(t.draw_count,0) AS draw_count
        FROM memberships m JOIN users u ON u.id=m.user_id
        LEFT JOIN (
            SELECT d.user_id,count(*) AS draw_count FROM draws d
            JOIN events e ON e.id=d.event_id
            WHERE {COUNTABLE} AND (CAST(:event AS uuid) IS NULL OR e.id=:event)
            GROUP BY d.user_id
        ) t ON t.user_id=m.user_id
        WHERE m.group_id=:g AND m.status='active' AND u.disabled_at IS NULL
        ORDER BY u.username""",
        **params,
    )


def check_voice(db, voice):
    if not one(db, "SELECT id FROM voices WHERE id=:voice AND active", voice=voice):
        fail(422, "invalid_voice", "Избери от списъка кой да чете късметите.")


@router.post("/groups", status_code=201, response_model=NewGroup)
def create_group(data: Settings, db: DB, user: User):
    u = user["id"]
    limit(db, f"group:{u}", 30, 3600)
    require_enabled_user(db, u)
    check_voice(db, data.default_voice_id)
    g = one(
        db,
        """INSERT INTO groups(name,kind,default_target_count,default_source_mode,default_voice_id)
        VALUES(:name,:kind,:default_target_count,:default_source_mode,:default_voice_id)
        RETURNING id""",
        **data.model_dump(),
    ).id
    db.execute(
        text("INSERT INTO memberships(group_id,user_id,role) VALUES(:g,:u,'owner')"),
        {"g": g, "u": u},
    )
    code = issue(db, g, u, NewCode(expires_in_days=2))
    return {**get_group(g, db, user), "code": code.code}


@router.patch("/groups/{g}", response_model=Group)
def update_group(g: UUID, data: EditSettings, db: DB, user: User):
    membership(db, g, user["id"], host=True, lock=True)
    if data.default_voice_id:
        check_voice(db, data.default_voice_id)
    db.execute(
        text("""UPDATE groups SET name=coalesce(:name,name),kind=coalesce(:kind,kind),
        default_voice_id=coalesce(:default_voice_id,default_voice_id),
        default_target_count=coalesce(:default_target_count,default_target_count),
        default_source_mode=coalesce(:default_source_mode,default_source_mode)
        WHERE id=:g"""),
        dict(g=g, **data.model_dump()),
    )
    audit(db, g, user["id"], "group.update")
    return get_group(g, db, user)


@router.post("/groups/{g}/codes", status_code=201)
def create_code(g: UUID, db: DB, user: User, data: NewCode | None = None) -> Issued:
    membership(db, g, user["id"], host=True, lock=True)
    return issue(db, g, user["id"], data or NewCode())


@router.get("/groups/{g}/codes", response_model=list[CodeInfo])
def list_codes(g: UUID, db: DB, user: User):
    membership(db, g, user["id"], host=True)
    return rows(
        db,
        "SELECT id,expires_at,uses,max_uses,revoked_at FROM invites WHERE group_id=:g ORDER BY created_at DESC",
        g=g,
    )


@router.delete("/groups/{g}/codes/{i}", status_code=204)
def revoke_code(g: UUID, i: UUID, db: DB, user: User):
    membership(db, g, user["id"], host=True, lock=True)
    if not one(
        db,
        "UPDATE invites SET revoked_at=clock_timestamp() WHERE group_id=:g AND id=:i RETURNING id",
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
    fail(409, "invalid_code", "Провери кода за трапезата или поискай нов от домакина.")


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
    membership(db, g, user["id"], host=True)
    return rows(
        db,
        """SELECT u.id,u.username,u.first_name,u.last_name,u.avatar_id,m.role FROM memberships m JOIN users u ON u.id=m.user_id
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
        text("DELETE FROM event_writers WHERE group_id=:g AND user_id=:u"),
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
        fail(
            409,
            "group_owner",
            "Преди да станеш от трапезата, предай домакинството на друг човек.",
        )
    deactivate_member(db, g, u)
    audit(db, g, u, "member.leave")


@router.patch("/groups/{g}/members/{u}", status_code=204)
def change_role(g: UUID, u: UUID, data: RoleChange, db: DB, user: User):
    actor = membership(db, g, user["id"], host=True, lock=True)
    target = membership(db, g, u)
    if data.action == "transfer":
        if actor != "owner" or target == "owner":
            forbidden()
        # The group lock serializes changes. Demote first to honor the single-owner index.
        for uid, role in ((user["id"], "admin"), (u, "owner")):
            db.execute(
                text("""UPDATE memberships SET role=:role,updated_at=clock_timestamp()
                WHERE group_id=:g AND user_id=:u"""),
                dict(g=g, u=uid, role=role),
            )
        audit(db, g, user["id"], "owner.transfer")
        return
    expected = "admin" if data.action == "demote" else "member"
    if target != expected or (data.action != "remove" and actor != "owner"):
        forbidden()
    if data.action == "remove":
        deactivate_member(db, g, u)
    else:
        db.execute(
            text("""UPDATE memberships SET role=:role,updated_at=clock_timestamp()
                WHERE group_id=:g AND user_id=:u"""),
            {"g": g, "u": u, "role": "admin" if data.action == "promote" else "member"},
        )
    audit(db, g, user["id"], "member." + data.action)


@router.post("/groups/{g}/invitations", status_code=201, response_model=Outgoing)
def invite(g: UUID, data: Recipient, db: DB, user: User):
    u = user["id"]
    limit(db, f"invite:{u}", 20, 600)
    limit(db, f"group_invite:{g}:{u}", 15, 600)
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
        """INSERT INTO personal_invites(group_id,user_id,invited_by,expires_at)
        VALUES(:g,:t,:u,clock_timestamp()+interval '7 days') ON CONFLICT DO NOTHING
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


@router.get("/groups/{g}/invitations", response_model=list[Outgoing])
def sent(g: UUID, db: DB, user: User):
    role = membership(db, g, user["id"])
    return rows(
        db,
        """SELECT p.id,u.username,p.expires_at FROM personal_invites p JOIN users u ON u.id=p.user_id
        WHERE p.group_id=:g AND (:host OR p.invited_by=:u) AND p.status='pending'
        AND p.expires_at>clock_timestamp() ORDER BY p.created_at DESC""",
        g=g,
        host=role != "member",
        u=user["id"],
    )


@router.delete("/groups/{g}/invitations/{i}", status_code=204)
def revoke_invitation(g: UUID, i: UUID, db: DB, user: User):
    role = membership(db, g, user["id"], lock=True)
    if not one(
        db,
        """UPDATE personal_invites SET status='revoked' WHERE id=:i AND group_id=:g
        AND status='pending' AND (:host OR invited_by=:u) RETURNING id""",
        i=i,
        g=g,
        host=role != "member",
        u=user["id"],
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
    audit(db, g, u, "invitation." + status)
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
    membership(db, g, user["id"], host=True)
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
