"""Membership mutations preserve historical draws and revoke access."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text

from data.projections import project_many
from data.repositories.group_access import ROLE_LABEL_SQL, PostgresGroupAccess, rows
from data.repositories.ownership import pass_ownership
from domain.entities import group_views as views


class PostgresMembershipRepository(PostgresGroupAccess):
    def members(self, g: UUID) -> Sequence[views.Member]:
        return project_many(
            views.Member,
            rows(
                self.db,
                f"""SELECT u.id,u.username,u.first_name,u.last_name,u.avatar_id,m.role,{ROLE_LABEL_SQL}
            FROM memberships m JOIN users u ON u.id=m.user_id
            WHERE group_id=:g AND status='active' AND disabled_at IS NULL ORDER BY m.created_at,u.id""",
                g=g,
            ),
        )

    def pass_ownership(self, g: UUID, u: UUID) -> None:
        pass_ownership(self.db, g, u)

    def deactivate(self, g: UUID, u: UUID) -> None:
        """Caller holds the group lock. Keep the membership for historical draws."""
        params = {"g": g, "u": u}
        self.db.execute(
            text("""UPDATE memberships SET status='removed',role='member',updated_at=clock_timestamp()
                WHERE group_id=:g AND user_id=:u"""),
            params,
        )
        self.db.execute(
            text("DELETE FROM fortune_proposals WHERE group_id=:g AND user_id=:u"),
            params,
        )
        self.db.execute(
            text("""UPDATE invites SET revoked_at=clock_timestamp()
                WHERE group_id=:g AND created_by=:u AND revoked_at IS NULL"""),
            params,
        )
        self.db.execute(
            text("""UPDATE personal_invites SET status='revoked' WHERE group_id=:g
                AND (invited_by=:u OR user_id=:u) AND status='pending'"""),
            params,
        )
