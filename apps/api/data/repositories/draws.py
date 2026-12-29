"""PostgreSQL projections and serialized allocation writes for a single transaction."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from data.repositories.stock import AVAILABLE, stock
from domain.interfaces.draws import DrawEvent, Stock

RESULT_SQL = """
SELECT d.request_id,d.id AS draw_id,d.event_id,f.display_text,a.first_name || ' ' || a.last_name AS author_name,d.drawn_at,
CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source,
(e.audio_mode='required' AND e.status IN ('open','scheduled') AND e.ends_at>clock_timestamp()) AS audio_available
FROM draws d JOIN fortunes f ON f.event_id=d.event_id AND f.id=d.fortune_id
LEFT JOIN users a ON a.id=f.author_id AND a.disabled_at IS NULL
JOIN events e ON e.id=d.event_id JOIN groups g ON e.group_id=g.id
JOIN memberships m ON m.group_id=g.id AND m.user_id=d.user_id
WHERE d.user_id=:u AND d.hidden_at IS NULL AND m.status='active' AND g.archived_at IS NULL
"""


class PostgresDrawRepository:
    def __init__(self, db: Session):
        self.db = db

    def commit(self):
        self.db.commit()

    def archive_access(self, e: UUID, u: UUID) -> bool:
        # Closed published events are shared. Never expose a draft or an expired
        # collection, even when housekeeping has not run yet.
        return bool(
            self.db.scalar(
                text("""SELECT e.audio_mode FROM events e
                JOIN groups g ON g.id=e.group_id AND g.archived_at IS NULL
                JOIN memberships m ON m.group_id=g.id AND m.status='active'
                JOIN users u ON u.id=m.user_id AND u.disabled_at IS NULL
                WHERE e.id=:e AND u.id=:u
                  AND (e.status='closed' OR (e.status IN ('scheduled','open') AND e.ends_at<=clock_timestamp()))
                  AND coalesce(e.purge_after,e.ends_at+interval '2160 hours')>clock_timestamp()
                FOR SHARE OF e,g,m,u"""),
                {"e": e, "u": u},
            )
        )

    def archive(self, e: UUID):
        # Do not join draws. The same list includes both claimed and unclaimed texts.
        return (
            self.db.execute(
                text("""SELECT f.display_text, u.first_name || ' ' || u.last_name AS author_name,
              CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source,
              NULL::text AS audio_url
              FROM fortunes f LEFT JOIN users u ON u.id=f.author_id AND u.disabled_at IS NULL
              WHERE f.event_id=:e ORDER BY f.id"""),
                {"e": e},
            )
            .mappings()
            .all()
        )

    def history(
        self,
        u: UUID,
        *,
        event: UUID | None,
        before: UUID | None,
        draw: UUID | None,
        limit: int,
    ):
        # Live and archived titles are shared, not snapshots from the day of a draw.
        # Both may contain a rename that happened after the recipient left.
        return (
            self.db.execute(
                text("""
        SELECT p.draw_id,p.event_id,coalesce(f.display_text,p.archived_text) AS display_text,
          p.source,p.drawn_at,a.first_name || ' ' || a.last_name AS author_name,
          CASE WHEN m.user_id IS NOT NULL THEN coalesce(e.title,o.title) ELSE 'Трапеза' END AS title,
          CASE WHEN m.user_id IS NOT NULL THEN g.name ELSE 'Трапеза' END AS group_name,
          (m.user_id IS NOT NULL AND d.id IS NOT NULL
           AND coalesce(e.purge_after,e.ends_at+interval '2160 hours','infinity')>clock_timestamp()) AS accessible,
          (m.user_id IS NOT NULL AND d.id IS NOT NULL
            AND e.audio_mode='required' AND e.status IN ('open','scheduled') AND e.ends_at>clock_timestamp()
            ) AS audio_available,
          CASE WHEN e.status IN ('open','scheduled') AND e.audio_mode='required' AND e.ends_at>clock_timestamp()
            AND m.user_id IS NOT NULL THEN e.ends_at END AS available_until
        FROM personal_fortunes p
        LEFT JOIN fortunes f ON f.event_id=p.event_id AND f.id=p.fortune_id
        LEFT JOIN archived_occasions o ON o.id=p.archive_id
        LEFT JOIN users a ON a.id=p.author_id AND a.disabled_at IS NULL
        LEFT JOIN draws d ON d.id=p.draw_id AND d.user_id=p.recipient_id AND d.hidden_at IS NULL
        LEFT JOIN events e ON e.id=f.event_id
        LEFT JOIN groups g ON g.id=coalesce(e.group_id,o.group_id) AND g.archived_at IS NULL
        LEFT JOIN memberships m ON m.group_id=g.id AND m.user_id=p.recipient_id AND m.status='active'
        WHERE p.recipient_id=:u AND (CAST(:event AS uuid) IS NULL OR p.event_id=:event)
          AND (CAST(:draw AS uuid) IS NULL OR p.draw_id=:draw)
          AND (CAST(:before AS uuid) IS NULL OR (p.drawn_at,p.draw_id)<(
              SELECT drawn_at,draw_id FROM personal_fortunes WHERE draw_id=:before AND recipient_id=:u))
        ORDER BY p.drawn_at DESC,p.draw_id DESC LIMIT :limit
        """),
                dict(u=u, event=event, draw=draw, before=before, limit=limit),
            )
            .mappings()
            .all()
        )

    def event(self, e: UUID, u: UUID, *, lock: bool) -> DrawEvent | None:
        # Keep the allocation lock before membership locks, as for table deletion.
        record = (
            self.db.execute(
                text(
                    """SELECT status,timezone,title,starts_at,ends_at,purge_after
            FROM events WHERE id=:e"""
                    + (" FOR UPDATE" if lock else "")
                ),
                {"e": e},
            )
            .mappings()
            .first()
        )
        if not record or not self.db.scalar(
            text("""
            SELECT true FROM events e JOIN memberships m ON m.group_id=e.group_id
            JOIN users u ON u.id=m.user_id JOIN groups g ON g.id=m.group_id
            WHERE e.id=:e AND e.status<>'draft' AND m.user_id=:u AND m.status='active' AND u.disabled_at IS NULL
              AND g.archived_at IS NULL FOR SHARE OF m,u,g"""),
            {"e": e, "u": u},
        ):
            return None
        return DrawEvent(**record)

    def now(self):
        return self.db.scalar(text("SELECT clock_timestamp()"))

    def transition(self, e: UUID, status: str):
        if status == "closed":
            sql = """UPDATE events SET status='closed',closed_at=ends_at,
            purge_after=ends_at+interval '2160 hours',version=version+1 WHERE id=:e"""
        elif status == "open":
            sql = "UPDATE events SET status='open',version=version+1 WHERE id=:e"
        else:
            raise ValueError("Invalid draw transition")
        self.db.execute(text(sql), {"e": e})

    def results(self, e: UUID, u: UUID):
        return (
            self.db.execute(
                text(RESULT_SQL + " AND d.event_id=:e ORDER BY d.drawn_at DESC"),
                {"e": e, "u": u},
            )
            .mappings()
            .all()
        )

    def stock(self, e: UUID) -> Stock:
        return stock(self.db, e)

    def existing(self, e: UUID, u: UUID, request_id: UUID):
        return (
            self.db.execute(
                text(RESULT_SQL + " AND d.event_id=:e AND d.request_id=:r"),
                {"e": e, "u": u, "r": request_id},
            )
            .mappings()
            .first()
        )

    def hidden(self, e: UUID, u: UUID, request_id: UUID) -> bool:
        return bool(
            self.db.scalar(
                text(
                    "SELECT 1 FROM draws WHERE user_id=:u AND event_id=:e AND request_id=:r AND hidden_at IS NOT NULL"
                ),
                {"e": e, "u": u, "r": request_id},
            )
        )

    def available(self, e: UUID):
        return self.db.scalars(
            text(f"""SELECT f.id FROM fortunes f JOIN events e ON e.id=f.event_id
            WHERE f.event_id=:e AND {AVAILABLE}"""),
            {"e": e},
        ).all()

    def allocate(self, e: UUID, u: UUID, request_id: UUID, fortune: UUID) -> bool:
        # Recheck at write time in case a lock wait crossed the deadline.
        return bool(
            self.db.scalar(
                text("""INSERT INTO draws(event_id,user_id,fortune_id,request_id)
            SELECT id,:u,:f,:r FROM events WHERE id=:e AND status='open'
              AND (starts_at IS NULL OR starts_at<=clock_timestamp())
              AND ends_at>clock_timestamp() RETURNING id"""),
                {"e": e, "u": u, "r": request_id, "f": fortune},
            )
        )
