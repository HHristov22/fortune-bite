"""Shared group access, locking and occasion visibility for authenticated operations."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.orm import Session

from data.projections import optional_scalar
from domain.policies.group_access import missing, require_role

# Show the same occasion on the dashboard, table and default portion counter.
OCCASION_ORDER = """CASE
    WHEN e.status IN ('open','scheduled') AND e.ends_at>now() AND e.starts_at<=now() THEN 0
    WHEN e.status='scheduled' AND e.starts_at>now() THEN 1
    ELSE 2 END,
    abs(extract(epoch from coalesce(e.starts_at,e.created_at)-now())),e.id"""

# Legacy open/scheduled occasions may have no deadline. They can still be
# closed manually. A closed occasion must always have a finite retention date.
RETAINED = """({event}.status NOT IN ('closed','scheduled','open')
    OR ({event}.status IN ('open','scheduled') AND {event}.ends_at IS NULL AND {event}.purge_after IS NULL)
    OR coalesce({event}.purge_after,{event}.ends_at+interval '2160 hours')>clock_timestamp())"""
VISIBLE_OCCASION = "e.group_id=:g AND " + RETAINED.format(event="e")


def one(db: Session, statement: str, **params: object) -> RowMapping | None:
    return db.execute(text(statement), params).mappings().one_or_none()


def rows(db: Session, statement: str, **params: object) -> Sequence[RowMapping]:
    return db.execute(text(statement), params).mappings().all()


def require_enabled_user(db: Session, u: UUID) -> None:
    if not one(
        db, "SELECT id FROM users WHERE id=:u AND disabled_at IS NULL FOR SHARE", u=u
    ):
        missing()


def lock_group(db: Session, g: UUID) -> None:
    if not one(
        db,
        "SELECT id FROM groups WHERE id=:g AND archived_at IS NULL FOR NO KEY UPDATE",
        g=g,
    ):
        missing()


def membership(
    db: Session, g: UUID, u: UUID, *, host: bool = False, lock: bool = False
) -> str:
    if lock:
        lock_group(db, g)
    role = optional_scalar(
        str,
        db.execute(
            text("""SELECT role FROM memberships m JOIN groups g ON g.id=m.group_id
        JOIN users u ON u.id=m.user_id WHERE m.group_id=:g AND m.user_id=:u
        AND m.status='active' AND g.archived_at IS NULL AND u.disabled_at IS NULL
        FOR SHARE OF m,u"""),
            dict(g=g, u=u),
        ).scalar_one_or_none(),
    )
    return require_role(role, host=host)


def audit(
    db: Session, g: UUID, u: UUID, action: str, event: UUID | None = None
) -> None:
    db.execute(
        text("""INSERT INTO audit_log(group_id,actor_id,action,event_id)
        VALUES(:g,:u,:action,:event)"""),
        {"g": g, "u": u, "action": action, "event": event},
    )


ROLE_LABEL_SQL = """CASE WHEN m.role='owner'
    THEN CASE WHEN u.gender='female' THEN 'Чорбаджийка' ELSE 'Чорбаджия' END
    ELSE CASE WHEN u.gender='female' THEN 'Гостенка' ELSE 'Гост' END END AS role_label"""


class PostgresGroupAccess:
    def __init__(self, db: Session):
        self.db = db

    def membership(
        self, g: UUID, u: UUID, *, host: bool = False, lock: bool = False
    ) -> str:
        return membership(self.db, g, u, host=host, lock=lock)

    def audit(self, g: UUID, u: UUID, action: str) -> None:
        audit(self.db, g, u, action)
