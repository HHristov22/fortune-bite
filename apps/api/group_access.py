"""Shared group access, locking and occasion visibility for authenticated operations."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from core import fail

# Show the same occasion on the dashboard, table and default portion counter.
OCCASION_ORDER = """CASE
    WHEN e.status IN ('open','scheduled') AND e.ends_at>now() AND e.starts_at<=now() THEN 0
    WHEN e.status='scheduled' AND e.starts_at>now() THEN 1
    ELSE 2 END,
    abs(extract(epoch from coalesce(e.starts_at,e.created_at)-now())),e.id"""

VISIBLE_OCCASION = """e.group_id=:g AND (e.status NOT IN ('closed','scheduled','open')
        OR coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp())"""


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
