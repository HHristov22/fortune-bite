"""Shared availability rules for the tray, event lists and allocations."""

from sqlalchemy import text

AVAILABLE = """
NOT EXISTS (SELECT FROM draws d WHERE d.event_id=f.event_id AND d.fortune_id=f.id)
AND (e.audio_mode='text_only' OR EXISTS (
    SELECT FROM audio_assets a
    WHERE a.event_id=f.event_id AND a.fortune_id=f.id AND a.status='ready'
))
"""
STOCK_SQL = f"""
SELECT count(*) AS total, count(*) FILTER (WHERE {AVAILABLE}) AS remaining
FROM fortunes f WHERE f.event_id=e.id
"""


def stock(db, event_id):
    return dict(
        db.execute(
            text(
                f"SELECT s.* FROM events e CROSS JOIN LATERAL ({STOCK_SQL}) s WHERE e.id=:e"
            ),
            {"e": event_id},
        )
        .mappings()
        .one()
    )
