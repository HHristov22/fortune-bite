"""Hashed codes, pending invitations and activation under the table lock."""

import hmac
from collections.abc import Sequence
from typing import TypedDict
from uuid import UUID

from sqlalchemy import text

from config.settings import env
from data.database.runtime import limit
from data.projections import (
    optional_scalar,
    project,
    project_many,
    project_optional,
    scalar,
)
from data.repositories.group_access import (
    PostgresGroupAccess,
    lock_group,
    one,
    require_enabled_user,
    rows,
)
from domain.entities import group_views as views
from domain.entities.groups import InvitationCode, Recipient
from domain.policies.invitations import INVITATION_HOURS


def digest(code: str) -> bytes:
    return hmac.digest(env["INVITE_PEPPER"].encode(), code.encode(), "sha256")


INBOX = """SELECT p.id,p.group_id,g.name AS group_name,
    s.first_name || ' ' || s.last_name AS invited_by,p.expires_at
    FROM personal_invites p JOIN groups g ON g.id=p.group_id
    JOIN memberships m ON m.group_id=p.group_id AND m.user_id=p.invited_by
    JOIN users s ON s.id=p.invited_by
    WHERE p.user_id=:u AND p.status='pending' AND p.expires_at>clock_timestamp()
    AND g.archived_at IS NULL AND m.status='active' AND s.disabled_at IS NULL"""


class _CodeRow(TypedDict):
    id: UUID
    uses: int
    max_uses: int | None


class _RecipientRow(TypedDict):
    id: UUID
    username: str


class PostgresInvitationRepository(PostgresGroupAccess):
    def limit(self, key: str, maximum: int, seconds: int) -> None:
        limit(self.db, key, maximum, seconds)

    def lock_group(self, g: UUID) -> None:
        lock_group(self.db, g)

    def issue(self, g: UUID, u: UUID, code: str) -> UUID:
        return scalar(
            UUID,
            self.db.execute(
                text("""INSERT INTO invites(group_id,created_by,code_digest,expires_at)
            VALUES(:g,:u,:digest,now()+:hours*interval '1 hour')
            RETURNING id"""),
                dict(g=g, u=u, digest=digest(code), hours=INVITATION_HOURS),
            ).scalar_one(),
        )

    def codes(self, g: UUID) -> Sequence[views.ActiveCode]:
        return project_many(
            views.ActiveCode,
            rows(
                self.db,
                """SELECT i.id, u.username AS created_by, i.expires_at
            FROM invites i JOIN users u ON u.id=i.created_by
            WHERE i.group_id=:g AND i.revoked_at IS NULL AND i.expires_at>clock_timestamp()
            AND (i.max_uses IS NULL OR i.uses<i.max_uses)
            ORDER BY i.created_at DESC""",
                g=g,
            ),
        )

    def revoke_code(self, g: UUID, i: UUID) -> bool:
        return (
            one(
                self.db,
                """UPDATE invites SET revoked_at=clock_timestamp()
            WHERE group_id=:g AND id=:i AND revoked_at IS NULL
              RETURNING id""",
                g=g,
                i=i,
            )
            is not None
        )

    def code_group(self, code: str) -> UUID | None:
        return optional_scalar(
            UUID,
            self.db.execute(
                text("SELECT group_id FROM invites WHERE code_digest=:key"),
                {"key": digest(code)},
            ).scalar_one_or_none(),
        )

    def active_code(self, g: UUID, u: UUID, code: str) -> InvitationCode | None:
        record = one(
            self.db,
            """SELECT id,max_uses,uses FROM invites WHERE group_id=:g AND code_digest=:key
            AND revoked_at IS NULL AND expires_at>clock_timestamp()
            AND NOT EXISTS (SELECT FROM memberships m WHERE m.group_id=:g AND m.user_id=:u
                AND m.status='removed' AND m.updated_at>=invites.created_at) FOR UPDATE""",
            g=g,
            u=u,
            key=digest(code),
        )
        return (
            InvitationCode(**project(_CodeRow, record)) if record is not None else None
        )

    def activate(self, g: UUID, u: UUID) -> bool:
        require_enabled_user(self.db, u)
        return (
            one(
                self.db,
                """INSERT INTO memberships(group_id,user_id,created_at) VALUES(:g,:u,clock_timestamp())
            ON CONFLICT(group_id,user_id) DO UPDATE SET status='active',role='member',
              rejoined_at=clock_timestamp(),updated_at=clock_timestamp()
            WHERE memberships.status='removed' RETURNING user_id""",
                g=g,
                u=u,
            )
            is not None
        )

    def increment_uses(self, i: UUID) -> None:
        self.db.execute(text("UPDATE invites SET uses=uses+1 WHERE id=:i"), {"i": i})

    def revoke_pending(self, g: UUID, u: UUID) -> None:
        self.db.execute(
            text("""UPDATE personal_invites SET status='revoked'
            WHERE group_id=:g AND user_id=:u AND status='pending'"""),
            {"g": g, "u": u},
        )

    def recipient(self, g: UUID, u: UUID, name: str) -> Recipient | None:
        target = one(
            self.db,
            """SELECT id,username FROM users WHERE username=:name AND disabled_at IS NULL
            AND id<>:u AND NOT EXISTS(SELECT 1 FROM memberships WHERE group_id=:g
            AND user_id=users.id AND status='active')""",
            name=name,
            g=g,
            u=u,
        )
        return (
            Recipient(**project(_RecipientRow, target)) if target is not None else None
        )

    def send(self, g: UUID, u: UUID, target: UUID) -> views.InvitationReceipt | None:
        self.db.execute(
            text("""UPDATE personal_invites SET status='expired' WHERE group_id=:g AND user_id=:t
            AND status='pending' AND expires_at<=clock_timestamp()"""),
            {"g": g, "t": target},
        )
        return project_optional(
            views.InvitationReceipt,
            one(
                self.db,
                """INSERT INTO personal_invites(group_id,user_id,invited_by,expires_at)
            VALUES(:g,:t,:u,now()+:hours*interval '1 hour') ON CONFLICT DO NOTHING
            RETURNING id,expires_at""",
                g=g,
                t=target,
                hours=INVITATION_HOURS,
                u=u,
            ),
        )

    def incoming(self, u: UUID) -> Sequence[views.IncomingInvitation]:
        return project_many(
            views.IncomingInvitation,
            rows(self.db, INBOX + " ORDER BY p.created_at DESC", u=u),
        )

    def outgoing(self, g: UUID, u: UUID) -> Sequence[views.OutgoingInvitation]:
        return project_many(
            views.OutgoingInvitation,
            rows(
                self.db,
                """SELECT p.id,u.username,p.expires_at FROM personal_invites p JOIN users u ON u.id=p.user_id
            WHERE p.group_id=:g AND p.invited_by=:u AND p.status='pending'
            AND p.expires_at>clock_timestamp() ORDER BY p.created_at DESC""",
                g=g,
                u=u,
            ),
        )

    def revoke_invitation(self, g: UUID, i: UUID, u: UUID) -> bool:
        return (
            one(
                self.db,
                """UPDATE personal_invites SET status='revoked' WHERE id=:i AND group_id=:g
            AND status='pending' AND invited_by=:u RETURNING id""",
                i=i,
                u=u,
                g=g,
            )
            is not None
        )

    def invitation_group(self, i: UUID, u: UUID) -> UUID | None:
        return optional_scalar(
            UUID,
            self.db.execute(
                text(
                    "SELECT group_id FROM personal_invites WHERE id=:i AND user_id=:u"
                ),
                {"i": i, "u": u},
            ).scalar_one_or_none(),
        )

    def sender(self, i: UUID, g: UUID, u: UUID) -> UUID | None:
        return optional_scalar(
            UUID,
            self.db.execute(
                text("""SELECT invited_by FROM personal_invites WHERE id=:i AND group_id=:g
            AND user_id=:u AND status='pending' AND expires_at>clock_timestamp() FOR UPDATE"""),
                {"i": i, "g": g, "u": u},
            ).scalar_one_or_none(),
        )

    def set_status(self, i: UUID, status: str) -> None:
        self.db.execute(
            text("UPDATE personal_invites SET status=:status WHERE id=:i"),
            {"i": i, "status": status},
        )
