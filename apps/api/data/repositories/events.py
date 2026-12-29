from collections.abc import Iterable, Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from data.audio import formats, queue
from data.repositories.group_access import (
    OCCASION_ORDER,
    RETAINED,
    VISIBLE_OCCASION,
    audit,
    membership,
    one,
    rows,
)
from data.repositories.stock import STOCK_SQL, with_stock
from data.repositories.voices import check_voice
from domain.entities.events import EventState
from domain.interfaces.events import CatalogEvent, Row
from domain.occasion import AudioMode, WriterMode

# A legacy event can return to editing and retain reusable recordings. Choose a
# default only on its first audio preparation, never on a later reopen.
RECORDING_REVISION = """CASE WHEN audio_mode='text_only' THEN 'unprepared'
    WHEN model_revision='unprepared' THEN :model ELSE model_revision END"""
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
    s.added AS count,s.total,s.remaining,s._recordings FROM events e CROSS JOIN LATERAL ({STOCK_SQL}) s """
FORTUNES = """SELECT f.id,display_text,
    EXISTS(SELECT FROM draws d WHERE d.event_id=f.event_id AND d.fortune_id=f.id) AS drawn,
    u.first_name || ' ' || u.last_name AS author_name,author_id,content_version,
    CASE WHEN builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source FROM fortunes f
    LEFT JOIN users u ON u.id=f.author_id AND u.disabled_at IS NULL
    WHERE event_id=:e """


READABLE_EVENT = f"""FROM events b WHERE b.id=:e AND {RETAINED.format(event="b")}
    FOR SHARE OF b"""


class PostgresEventRepository:
    """All operations share the request transaction and its event lock."""

    def __init__(self, db: Session):
        self.db = db

    def summary(self, e: UUID, u: UUID) -> Row:
        return with_stock(one(self.db, EVENT + "WHERE e.id=:e", e=e, u=u))

    def proposals(self, e: UUID, u: UUID, owner: bool) -> Sequence[Row]:
        return rows(
            self.db,
            """SELECT p.id,p.display_text,u.first_name || ' ' || u.last_name AS author_name,
            CASE WHEN p.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source
            FROM fortune_proposals p JOIN users u ON u.id=p.user_id AND u.disabled_at IS NULL
            WHERE p.event_id=:e AND (:owner OR p.user_id=:u) ORDER BY p.created_at,p.id""",
            e=e,
            u=u,
            owner=owner,
        )

    def list_events(
        self, g: UUID, u: UUID, view: str | None, before: UUID | None
    ) -> Sequence[Row] | Row:
        if view != "past":
            active = f"AND NOT {READ_ONLY}" if view == "current" else ""
            visible = rows(
                self.db,
                EVENT + f"WHERE {VISIBLE_OCCASION} {active} ORDER BY {OCCASION_ORDER}",
                g=g,
                u=u,
            )
            return [with_stock(row) for row in visible]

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
            self.db,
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
            "items": [with_stock(row) for row in page],
            "next_before": page[-1].id if page and page[-1].has_more else None,
        }

    def sync_size(self, event: EventState) -> None:
        self.db.execute(
            text("""UPDATE events SET target_count=greatest(1,
                  (SELECT count(*) FROM fortunes WHERE event_id=:e)) WHERE id=:e"""),
            {"e": event.id},
        )

    def membership(self, g: UUID, u: UUID, *, host: bool = False) -> str:
        return membership(self.db, g, u, host=host)

    def audit(self, g: UUID, u: UUID, action: str, e: UUID) -> None:
        audit(self.db, g, u, action, e)

    def check_voice(self, voice: str, mode: AudioMode) -> None:
        check_voice(self.db, voice, mode)

    def enqueue_new(self, e: UUID) -> None:
        return queue.enqueue_new(self.db, e)

    def enqueue(self, e: UUID) -> bool:
        return queue.enqueue(self.db, e)

    def ready(self, e: UUID) -> bool:
        return queue.ready(self.db, e)

    def invalidate(self, e: UUID) -> None:
        return queue.invalidate(self.db, e)

    def lock(self, e: UUID) -> EventState | None:
        row = one(
            self.db,
            """SELECT id, group_id, version, ends_at, status, audio_mode, voice_id, writer_mode
                FROM events WHERE id=:e FOR UPDATE""",
            e=e,
        )
        return EventState(**row) if row else None

    def catalog_event(self, e: UUID) -> CatalogEvent | None:
        row = one(
            self.db, "SELECT b.group_id, b.status, b.ends_at " + READABLE_EVENT, e=e
        )
        return CatalogEvent(**row) if row is not None else None

    def readable(self, e: UUID) -> Row | None:
        return one(
            self.db,
            """SELECT b.group_id, EXISTS(SELECT FROM events x WHERE x.group_id=b.group_id
                    AND x.legacy_extra) AS has_legacy """
            + READABLE_EVENT,
            e=e,
        )

    def member_counts(self, e: UUID, group_id: UUID) -> Row:
        return one(
            self.db,
            """
                SELECT count(*) AS member_count,
                  count(*) FILTER(WHERE EXISTS(SELECT FROM draws d WHERE d.event_id=:e AND d.user_id=m.user_id)) AS drawn_count
                FROM memberships m JOIN users u ON u.id=m.user_id
                WHERE m.group_id=:g AND m.status='active' AND u.disabled_at IS NULL
            """,
            e=e,
            g=group_id,
        )

    def write_mode(self, event: EventState, mode: WriterMode) -> None:
        self.db.execute(
            text("UPDATE events SET writer_mode=:mode WHERE id=:e"),
            {"e": event.id, "mode": mode},
        )

    def save_settings(self, e: UUID, values: Row) -> None:
        if "ends_at" in values:
            self.db.execute(
                text("""UPDATE events SET timezone='Europe/Sofia', ends_at=:ends_at
                    WHERE id=:e AND status='draft' AND ends_at IS NULL"""),
                {"e": e, "ends_at": values["ends_at"]},
            )
        self.db.execute(
            text(
                "UPDATE events SET voice_id=:voice_id, audio_mode=:audio_mode WHERE id=:e"
            ),
            {**values, "e": e},
        )

    def duplicate(
        self, event: EventState, values: Row, exclude: UUID | None
    ) -> Row | None:
        return one(
            self.db,
            """SELECT id FROM fortunes WHERE event_id=:e AND normalized_key=:key AND id IS DISTINCT FROM :f
                UNION ALL SELECT id FROM fortune_proposals WHERE event_id=:e AND normalized_key=:key LIMIT 1""",
            e=event.id,
            key=values["key"],
            f=exclude,
        )

    def fortune_count(self, event: EventState) -> int:
        return self.db.scalar(
            text("SELECT count(*) FROM fortunes WHERE event_id=:e"), {"e": event.id}
        )

    def proposal_count(self, e: UUID) -> int:
        return self.db.scalar(
            text("SELECT count(*) FROM fortune_proposals WHERE event_id=:e"), {"e": e}
        )

    def admit(self, event: EventState, values: Row, author: UUID) -> None:
        self.db.execute(
            text("""INSERT INTO fortunes(event_id,group_id,author_id,display_text,spoken_text,normalized_key)
                VALUES(:e,:g,:u,:display,:spoken,:key)"""),
            {**values, "e": event.id, "g": event.group_id, "u": author},
        )

    def proposal(self, e: UUID, p: UUID) -> Row | None:
        return one(
            self.db,
            "SELECT * FROM fortune_proposals WHERE event_id=:e AND id=:p",
            e=e,
            p=p,
        )

    def fortune(self, e: UUID, f: UUID) -> Row | None:
        return one(
            self.db,
            "SELECT author_id,content_version FROM fortunes WHERE event_id=:e AND id=:f",
            e=e,
            f=f,
        )

    def drawn(self, e: UUID, f: UUID) -> bool:
        return self.db.scalar(
            text(
                "SELECT EXISTS(SELECT FROM draws WHERE event_id=:e AND fortune_id=:f)"
            ),
            {"e": e, "f": f},
        )

    def update(self, e: UUID, f: UUID, values: Row) -> None:
        self.db.execute(
            text("""UPDATE fortunes SET display_text=:display,spoken_text=:spoken,normalized_key=:key,
                content_version=content_version+1 WHERE event_id=:e AND id=:f"""),
            {**values, "e": e, "f": f},
        )

    def discard_assets(self, e: UUID, f: UUID) -> None:
        self.db.execute(
            text("DELETE FROM audio_assets WHERE event_id=:e AND fortune_id=:f"),
            {"e": e, "f": f},
        )

    def remove(self, e: UUID, f: UUID) -> None:
        self.db.execute(
            text("DELETE FROM fortunes WHERE event_id=:e AND id=:f"), {"e": e, "f": f}
        )

    def catalog(self, e: UUID, u: UUID, owner: bool) -> Sequence[Row]:
        return rows(
            self.db,
            """SELECT b.id,b.display_text,
                EXISTS(SELECT FROM fortunes f WHERE f.event_id=:e
                       AND (f.builtin_id=b.id OR f.normalized_key=b.normalized_key)
                UNION ALL SELECT FROM fortune_proposals p WHERE p.event_id=:e
                       AND (:owner OR p.user_id=:u)
                       AND (p.builtin_id=b.id OR p.normalized_key=b.normalized_key)) AS added
                FROM builtin_fortunes b WHERE b.active ORDER BY b.display_text,b.id""",
            e=e,
            u=u,
            owner=owner,
        )

    def lock_catalog(self, event: EventState, ids: Sequence[UUID]) -> Sequence[Row]:
        # Hold a shared lock through commit so a catalog refresh cannot change approved text.
        return rows(
            self.db,
            """SELECT b.id,b.display_text,b.spoken_text,b.normalized_key FROM builtin_fortunes b
                WHERE b.active AND b.id=ANY(CAST(:ids AS uuid[]))
                AND NOT EXISTS(SELECT FROM fortunes f WHERE f.event_id=:e
                               AND (f.builtin_id=b.id OR f.normalized_key=b.normalized_key))
                AND NOT EXISTS(SELECT FROM fortune_proposals p WHERE p.event_id=:e
                               AND (p.builtin_id=b.id OR p.normalized_key=b.normalized_key))
                ORDER BY b.id FOR SHARE OF b""",
            e=event.id,
            ids=list(ids),
        )

    def save_catalog(
        self, event: EventState, selected: Sequence[Row], proposer: UUID | None
    ) -> None:
        statement = (
            """INSERT INTO fortune_proposals(event_id,group_id,user_id,builtin_id,display_text,spoken_text,normalized_key)
               VALUES(:e,:g,:u,:id,:display_text,:spoken_text,:normalized_key)"""
            if proposer is not None
            else """INSERT INTO fortunes(event_id,group_id,builtin_id,display_text,spoken_text,normalized_key)
               VALUES(:e,:g,:id,:display_text,:spoken_text,:normalized_key)"""
        )
        self.db.execute(
            text(statement),
            [
                {**entry, "e": event.id, "g": event.group_id, "u": proposer}
                for entry in selected
            ],
        )

    def text_only(self, e: UUID) -> None:
        self.db.execute(
            text(
                "UPDATE events SET audio_mode='text_only',model_revision='unprepared' WHERE id=:e"
            ),
            {"e": e},
        )

    def now(self) -> datetime:
        return self.db.scalar(text("SELECT clock_timestamp()"))

    def start(self, e: UUID, now: datetime) -> None:
        self.db.execute(
            text("UPDATE events SET starts_at=:now WHERE id=:e"), {"e": e, "now": now}
        )

    def close(self, e: UUID, when: datetime) -> None:
        self.db.execute(
            text("""UPDATE events SET status='closed',closed_at=:when,purge_after=CAST(:when AS timestamptz)+interval '2160 hours'
                WHERE id=:e"""),
            {"e": e, "when": when},
        )

    def discard(self, e: UUID) -> None:
        self.db.execute(text("DELETE FROM events WHERE id=:e"), {"e": e})

    def advance(self, event: EventState, status: str | None) -> UUID | None:
        return self.db.scalar(
            text("""UPDATE events SET version=version+1,status=coalesce(:status,status)
                     WHERE id=:e AND (ends_at IS NULL OR ends_at>clock_timestamp()) RETURNING id"""),
            {"e": event.id, "status": status},
        )

    def fortunes(self, e: UUID, u: UUID, owner: bool) -> Sequence[Row]:
        return rows(
            self.db,
            FORTUNES + " AND (:owner OR f.author_id=:u) ORDER BY f.id",
            e=e,
            owner=owner,
            u=u,
        )

    def has_fortunes(self, e: UUID) -> bool:
        return self.db.scalar(
            text("SELECT EXISTS(SELECT FROM fortunes WHERE event_id=:e)"), {"e": e}
        )

    def by_author(self, e: UUID, u: UUID) -> Sequence[Row]:
        return rows(self.db, FORTUNES + " AND author_id=:u ORDER BY f.id", e=e, u=u)

    def open_event(self, event: EventState) -> None:
        self.db.execute(
            text(f"""UPDATE events SET status='open',starts_at=clock_timestamp(),
                    model_revision={RECORDING_REVISION} WHERE id=:e AND ends_at>clock_timestamp()"""),
            {"e": event.id, "model": formats.registry.current.MODEL_REVISION},
        )

    def propose(self, event: EventState, values: Row, u: UUID) -> None:
        self.db.execute(
            text("""INSERT INTO fortune_proposals(event_id,group_id,user_id,display_text,normalized_key)
                    VALUES(:e,:g,:u,:display,:key)"""),
            {**values, "e": event.id, "g": event.group_id, "u": u},
        )

    def delete_proposal(self, e: UUID, p: UUID) -> UUID | None:
        return self.db.scalar(
            text(
                "DELETE FROM fortune_proposals WHERE event_id=:e AND id=:p RETURNING id"
            ),
            {"e": e, "p": p},
        )

    def withdraw(self, e: UUID, p: UUID, u: UUID) -> UUID | None:
        return self.db.scalar(
            text(
                "DELETE FROM fortune_proposals WHERE event_id=:e AND id=:p AND user_id=:u RETURNING id"
            ),
            {"e": e, "p": p, "u": u},
        )

    def reset(self, e: UUID) -> None:
        self.db.execute(
            text(
                "UPDATE events SET starts_at=NULL, status='collecting', model_revision='unprepared' WHERE id=:e"
            ),
            {"e": e},
        )

    def spoken(self, event: EventState) -> Iterable[str]:
        return self.db.scalars(
            text(
                "SELECT coalesce(spoken_text,display_text) FROM fortunes WHERE event_id=:e"
            ),
            {"e": event.id},
        )

    def prepare(self, e: UUID) -> None:
        self.db.execute(
            text(
                f"UPDATE events SET status='preparing',model_revision={RECORDING_REVISION} WHERE id=:e"
            ),
            {"e": e, "model": formats.registry.current.MODEL_REVISION},
        )

    def has_private_text(self, e: UUID) -> int | None:
        return self.db.scalar(
            text(
                """select 1 from fortunes where event_id=:e and author_id is not null
                        union all select 1 from fortune_proposals where event_id=:e limit 1"""
            ),
            dict(e=e),
        )
