"""Table projections, locks and atomic writes for the primary occasion."""

from collections.abc import Sequence
from datetime import datetime
from typing import TypedDict
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import RowMapping

from data.database.runtime import limit
from data.projections import (
    ProjectionError,
    optional_scalar,
    project,
    project_json,
    project_many,
    scalar,
)
from data.repositories.events import EVENT, FORTUNE_ROWS, PROPOSAL_ROWS
from data.repositories.group_access import (
    OCCASION_ORDER,
    RETAINED,
    ROLE_LABEL_SQL,
    VISIBLE_OCCASION,
    PostgresGroupAccess,
    one,
    require_enabled_user,
    rows,
)
from data.repositories.stock import RECORDINGS, STOCK_SQL, recording_counts, with_stock
from data.repositories.voices import check_voice
from domain.entities import group_views as views
from domain.entities.event_views import EventView, FortuneView, ProposalView
from domain.entities.groups import TableSettings
from domain.occasion import AudioMode
from domain.voice_selection import Voice

MY_GROUPS = f"""SELECT g.id,g.name,g.kind,
    g.default_voice_id,m.role,{ROLE_LABEL_SQL},b.id AS event_id,
    CASE WHEN b.ends_at<=now() THEN 'closed' ELSE b.status END AS occasion_status,
    EXISTS(SELECT FROM events x WHERE x.group_id=g.id AND x.legacy_extra) AS has_legacy,
    (SELECT json_build_object('id',e.id,'title',e.title,'starts_at',e.starts_at,
        'total',s.total,'remaining',s.remaining,'_recordings',s._recordings,
        'status',CASE WHEN e.starts_at<=now() THEN 'open' ELSE 'scheduled' END)
     FROM events e
     CROSS JOIN LATERAL ({STOCK_SQL}) s
     WHERE e.group_id=g.id AND e.status IN ('open','scheduled') AND e.ends_at>now()
       AND e.starts_at IS NOT NULL
     ORDER BY {OCCASION_ORDER} LIMIT 1
    ) AS nearest_event
    FROM groups g JOIN memberships m ON m.group_id=g.id JOIN users u ON u.id=m.user_id
    LEFT JOIN events b ON b.group_id=g.id AND NOT b.legacy_extra
      AND {RETAINED.format(event="b")}
    WHERE m.user_id=:u AND m.status='active' AND u.disabled_at IS NULL AND g.archived_at IS NULL"""


def _with_nearest_event(row: RowMapping) -> views.Group:
    result = dict(row)
    if (event := result.get("nearest_event")) is not None:
        # json_build_object encodes these as strings even though the same
        # columns are UUID and datetime in the rest of the table projection.
        if not isinstance(event, dict):
            raise ProjectionError("Invalid nearest event")
        nearest = event.copy()
        event_id, started = nearest.get("id"), nearest.get("starts_at")
        if not isinstance(event_id, str) or not isinstance(started, str):
            raise ProjectionError(
                "Missing or invalid nearest event identity or start time"
            )
        try:
            nearest["id"] = UUID(event_id)
            nearest["starts_at"] = datetime.fromisoformat(started)
        except ValueError:
            raise ProjectionError(
                "Invalid nearest event identity or start time"
            ) from None
        result["nearest_event"] = with_stock(views.NearestEvent, nearest)
    return project(views.Group, result)


PORTIONS = f"""SELECT u.username,u.first_name,u.last_name,u.avatar_id,m.role,{ROLE_LABEL_SQL},
    coalesce(t.draw_count,0) AS draw_count
    FROM memberships m JOIN users u ON u.id=m.user_id
    LEFT JOIN (
        SELECT d.user_id,count(*) AS draw_count FROM draws d
        WHERE d.event_id={{event}} GROUP BY d.user_id
    ) t ON t.user_id=m.user_id
    WHERE m.group_id=:g AND m.status='active' AND u.disabled_at IS NULL
    ORDER BY u.username"""


class _Sections(TypedDict):
    group: views.TableHeader
    counts: list[views.DrawCount]
    fortunes: list[FortuneView]
    proposals: list[ProposalView]


# One statement, one MVCC snapshot. Start with the caller's membership, then
# scope every collection to its primary event. No recipient or recording keys
# enter the sections. Legacy tables keep their separate occasion selector.
OVERVIEW = f"""
WITH visible AS MATERIALIZED (
    SELECT g.id,g.name,g.kind,m.role,{ROLE_LABEL_SQL},
        EXISTS(SELECT FROM events x WHERE x.group_id=g.id AND x.legacy_extra) AS has_legacy
    FROM groups g JOIN memberships m ON m.group_id=g.id JOIN users u ON u.id=m.user_id
    WHERE g.id=:g AND m.user_id=:u AND m.status='active'
        AND u.disabled_at IS NULL AND g.archived_at IS NULL
)
SELECT event.*,statement_timestamp() AS as_of,
    json_build_object(
        'group',row_to_json(t),
        'counts',ARRAY(SELECT c FROM ({PORTIONS.format(event="event.id")}) c WHERE event.id IS NOT NULL),
        'fortunes',ARRAY(SELECT f FROM (
            {FORTUNE_ROWS} WHERE f.event_id=event.id AND (event.is_owner OR f.author_id=:u)
            ORDER BY f.id
        ) f),
        'proposals',ARRAY(SELECT p FROM (
            {PROPOSAL_ROWS} WHERE p.event_id=event.id AND (event.is_owner OR p.user_id=:u)
            ORDER BY p.created_at,p.id
        ) p)
    )::text AS sections
FROM visible t
LEFT JOIN LATERAL (
    {EVENT} WHERE e.group_id=t.id AND NOT e.legacy_extra AND NOT t.has_legacy
        AND {RETAINED.format(event="e")}
) event ON true
"""


class PostgresGroupRepository(PostgresGroupAccess):
    def snapshot(self, g: UUID, u: UUID) -> views.TableSnapshot | None:
        row = one(self.db, OVERVIEW, g=g, u=u)
        if row is None:
            return None
        fields = dict(row)
        sections = project_json(_Sections, fields.pop("sections"))
        as_of = scalar(datetime, fields.pop("as_of"))
        event = with_stock(EventView, fields) if fields["id"] is not None else None
        return {**sections, "event": event, "as_of": as_of}

    def groups(self, u: UUID) -> Sequence[views.Group]:
        return [
            _with_nearest_event(row)
            for row in rows(self.db, MY_GROUPS + " ORDER BY g.created_at DESC", u=u)
        ]

    def archived(self, u: UUID) -> Sequence[views.ArchivedGroup]:
        return project_many(
            views.ArchivedGroup,
            rows(
                self.db,
                """SELECT g.id,g.name,g.archived_at FROM groups g JOIN memberships m ON m.group_id=g.id
            JOIN users u ON u.id=m.user_id WHERE m.user_id=:u AND m.status='active'
            AND m.role='owner' AND u.disabled_at IS NULL
            AND g.archived_at IS NOT NULL ORDER BY g.archived_at DESC""",
                u=u,
            ),
        )

    def group(self, g: UUID, u: UUID) -> views.Group | None:
        row = one(self.db, MY_GROUPS + " AND g.id=:g", g=g, u=u)
        return _with_nearest_event(row) if row else None

    def deletion_role(self, g: UUID, u: UUID, *, lock: bool) -> str | None:
        # Include previously archived tables, which regular membership lookup hides.
        return optional_scalar(
            str,
            self.db.execute(
                text(
                    """SELECT m.role FROM memberships m JOIN users u ON u.id=m.user_id
            WHERE m.group_id=:g AND m.user_id=:u AND m.status='active'
              AND u.disabled_at IS NULL"""
                    + (" FOR SHARE OF m,u" if lock else "")
                ),
                dict(g=g, u=u),
            ).scalar_one_or_none(),
        )

    def lock_for_deletion(self, g: UUID) -> bool:
        # Lock all occasions in stable order before the group, like draws and audio finalization.
        self.db.execute(
            text("SELECT id FROM events WHERE group_id=:g ORDER BY id FOR UPDATE"),
            {"g": g},
        ).all()
        return (
            one(self.db, "SELECT id FROM groups WHERE id=:g FOR UPDATE", g=g)
            is not None
        )

    def delete(self, g: UUID) -> None:
        # Event triggers keep received texts and queue audio deletion before memberships go.
        for table in (
            "audit_log",
            "events",
            "personal_invites",
            "invites",
            "memberships",
        ):
            self.db.execute(text(f"DELETE FROM {table} WHERE group_id=:g"), {"g": g})
        self.db.execute(text("DELETE FROM groups WHERE id=:g"), {"g": g})

    def occasion(self, g: UUID, event: UUID | None) -> UUID | None:
        return optional_scalar(
            UUID,
            self.db.execute(
                text(f"""SELECT e.id FROM events e WHERE {VISIBLE_OCCASION}
            AND (CAST(:event AS uuid) IS NULL OR e.id=:event)
            ORDER BY {OCCASION_ORDER} LIMIT 1"""),
                dict(g=g, event=event),
            ).scalar_one_or_none(),
        )

    def counts(self, g: UUID, event: UUID | None) -> Sequence[views.DrawCount]:
        return project_many(
            views.DrawCount,
            rows(
                self.db,
                PORTIONS.format(event=":event"),
                g=g,
                event=event,
            ),
        )

    def limit(self, key: str, maximum: int, seconds: int) -> None:
        limit(self.db, key, maximum, seconds)

    def require_enabled_user(self, u: UUID) -> None:
        require_enabled_user(self.db, u)

    def check_voice(self, voice: Voice, audio_mode: AudioMode) -> None:
        check_voice(self.db, voice, audio_mode)

    def now(self) -> datetime:
        return scalar(
            datetime, self.db.execute(text("SELECT clock_timestamp()")).scalar_one()
        )

    def create(self, u: UUID, settings: TableSettings, deadline: datetime) -> UUID:
        g = scalar(
            UUID,
            self.db.execute(
                text("""INSERT INTO groups(name,kind,default_voice_id)
            VALUES(:name,:kind,:default_voice_id)
            RETURNING id"""),
                dict(
                    name=settings.name,
                    kind=settings.kind,
                    default_voice_id=settings.default_voice_id,
                ),
            ).scalar_one(),
        )
        self.db.execute(
            text(
                "INSERT INTO memberships(group_id,user_id,role) VALUES(:g,:u,'owner')"
            ),
            {"g": g, "u": u},
        )
        self.db.execute(
            text("""INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,status,ends_at,audio_mode,writer_mode)
            VALUES(:g,:u,:name,1,:default_voice_id,'unprepared','collecting',:deadline,:audio_mode,:writer_mode)"""),
            dict(
                g=g,
                u=u,
                deadline=deadline,
                name=settings.name,
                default_voice_id=settings.default_voice_id,
                audio_mode=settings.audio_mode,
                writer_mode=settings.writer_mode,
            ),
        )
        return g

    def active(self, g: UUID, u: UUID) -> bool:
        return (
            one(
                self.db,
                "SELECT user_id FROM memberships WHERE group_id=:g AND user_id=:u AND status='active'",
                g=g,
                u=u,
            )
            is not None
        )

    def lock_occasion(self, g: UUID) -> None:
        one(
            self.db,
            "SELECT id FROM events WHERE group_id=:g AND NOT legacy_extra FOR UPDATE",
            g=g,
        )

    def rename(self, g: UUID, name: str) -> None:
        params = dict(g=g, name=name)
        self.db.execute(text("UPDATE groups SET name=:name WHERE id=:g"), params)
        self.db.execute(
            text("""UPDATE events SET title=:name,version=version+1
            WHERE group_id=:g AND NOT legacy_extra AND title<>:name
              AND status<>'closed' AND (ends_at IS NULL OR ends_at>clock_timestamp())"""),
            params,
        )

    def audio_overview(self, g: UUID) -> views.AudioOverview:
        result = (
            self.db.execute(
                text(f"""SELECT json_agg({RECORDINGS}) AS _recordings,
                   (SELECT count(*) FROM voices WHERE active) AS voices,
                   (SELECT max(last_seen_at) FROM voices WHERE active) AS synced
               FROM events e JOIN fortunes f ON f.event_id=e.id
               WHERE e.group_id=:g AND e.status<>'closed' AND e.audio_mode='required'
                 AND (e.ends_at IS NULL OR e.ends_at>now())
                 AND EXISTS (SELECT FROM audio_assets a WHERE a.event_id=e.id
                     AND a.fortune_id=f.id AND a.status<>'obsolete')"""),
                {"g": g},
            )
            .mappings()
            .one()
        )
        fields = dict(result)
        if set(fields) != {"voices", "synced", "_recordings"}:
            raise ProjectionError("Unexpected audio overview columns")
        counts = recording_counts(fields.pop("_recordings"))
        return project(views.AudioOverview, {**fields, **counts})
