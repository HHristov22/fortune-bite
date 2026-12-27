"""Availability and portion sizes shared across list, detail and draw queries."""

from sqlalchemy import text

DRAWN = (
    """EXISTS (SELECT FROM draws d WHERE d.event_id=f.event_id AND d.fortune_id=f.id)"""
)
RECORDED = """EXISTS (
    SELECT FROM audio_assets a
    WHERE a.event_id=f.event_id AND a.fortune_id=f.id AND a.status='ready'
)"""
AVAILABLE = f"NOT {DRAWN} AND (e.audio_mode='text_only' OR {RECORDED})"
# A recording under repair never returns a drawn portion to the tray.
STOCK_SQL = f"""
SELECT count(*) AS added,
       count(builtin_id) AS builtin_count,
       count(*) FILTER (WHERE drawn OR playable) AS total,
       count(*) FILTER (WHERE NOT drawn AND playable) AS remaining,
       count(*) FILTER (WHERE NOT drawn AND NOT playable AND NOT failed) AS pending,
       count(*) FILTER (WHERE NOT drawn AND NOT playable AND failed) AS failed
FROM (
    SELECT f.builtin_id, {DRAWN} AS drawn,
       (e.status='closed' OR e.ends_at<=clock_timestamp() OR e.audio_mode='text_only' OR {RECORDED}) AS playable,
       EXISTS (SELECT FROM audio_assets a WHERE a.event_id=f.event_id
           AND a.fortune_id=f.id AND a.status='failed') AS failed
    FROM fortunes f WHERE f.event_id=e.id
) portions
"""


def stock(db, event_id):
    return dict(
        db.execute(
            text(
                f"SELECT s.total,s.remaining,s.pending,s.failed FROM events e CROSS JOIN LATERAL ({STOCK_SQL}) s WHERE e.id=:e"
            ),
            {"e": event_id},
        )
        .mappings()
        .one()
    )
