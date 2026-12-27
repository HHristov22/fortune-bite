"""Atomically pass a table to one of its remaining active members."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from core import fail


def pass_ownership(
    db: Session, group_id: UUID, owner_id: UUID, *, archived: bool = False
) -> None:
    """Caller holds the group lock and removes the outgoing member before commit."""
    params = {"g": group_id, "u": owner_id}
    # Demote first to satisfy one_group_owner. Failure rolls back both changes.
    if not db.scalar(
        text("""UPDATE memberships SET role='member',updated_at=clock_timestamp()
        WHERE group_id=:g AND user_id=:u AND role='owner' AND status='active'
        RETURNING user_id"""),
        params,
    ):
        fail(409, "membership_changed", "Трапезата се промени. Опитай отново.")

    successor = db.scalar(
        text("""UPDATE memberships SET role='owner',updated_at=clock_timestamp()
        WHERE group_id=:g AND user_id=(
            SELECT m.user_id FROM memberships m JOIN users u ON u.id=m.user_id
            WHERE m.group_id=:g AND m.user_id<>:u AND m.status='active'
              AND m.role='member' AND u.disabled_at IS NULL
            ORDER BY random() LIMIT 1 FOR SHARE OF u
        ) RETURNING user_id"""),
        params,
    )
    if successor is None:
        if archived:
            # Only an empty, already archived table may lose its final member.
            return
        fail(
            409,
            "group_owner",
            "На трапезата няма друг човек. Покани гост или я архивирай от настройките.",
        )
    db.execute(
        text("""INSERT INTO audit_log(group_id,actor_id,action)
        VALUES (:g,:u,'owner.depart'),(:g,:successor,'owner.assigned')"""),
        {**params, "successor": successor},
    )
