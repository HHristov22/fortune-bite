"""One readiness decision for table counts, draws and personal playback links."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import text

from data.audio import formats
from domain.interfaces.audio import Row

DRAWN = (
    """EXISTS (SELECT FROM draws d WHERE d.event_id=f.event_id AND d.fortune_id=f.id)"""
)

# The adapter, not SQL, knows how a particular version fingerprints its reading.
# Project the candidate metadata in the same statement as its fortune. Never load
# objects from storage while holding an event lock or expose this data over HTTP.
RECORDINGS = """(
    SELECT json_agg(json_build_object(
        'status',ra.status,'object_key',ra.object_key,'fingerprint',ra.fingerprint,
        'event_id',f.event_id,'fortune_id',f.id,'content_version',f.content_version,
        'spoken_text',coalesce(f.spoken_text,f.display_text),
        'voice_id',e.voice_id,'model_revision',e.model_revision,'speed',1.00::text,'melody',1.00::text))
    FROM audio_assets ra
    WHERE ra.event_id=f.event_id AND ra.fortune_id=f.id AND ra.status<>'obsolete'
)"""


def recording_state(
    candidates: Sequence[Row] | None,
) -> Literal["ready", "failed", "pending"]:
    """A missing file under repair is pending. Incompatible metadata cannot play."""
    failed = False
    for row in candidates or ():
        # Restore the same types and decimal precision as queue.versions().
        version = {
            **row,
            "event_id": UUID(row["event_id"]),
            "fortune_id": UUID(row["fortune_id"]),
            "speed": Decimal(row["speed"]),
            "melody": Decimal(row["melody"]),
        }
        if row["status"] == "failed" or not formats.matches_fingerprint(version):
            failed = True
        elif row["status"] == "ready":
            return "ready"
    return "failed" if failed else "pending"


# A recording under repair never returns a drawn portion to the tray. Closed
# occasions keep all texts accessible even after their recordings are retired.
_IMMEDIATE = "(e.status='closed' OR e.ends_at<=statement_timestamp() OR e.audio_mode='text_only')"
STOCK_SQL = f"""
SELECT count(*) AS added, count(f.builtin_id) AS builtin_count,
       count(*) FILTER (WHERE d.id IS NOT NULL OR {_IMMEDIATE}) AS total,
       count(*) FILTER (WHERE d.id IS NULL AND {_IMMEDIATE}) AS remaining,
       json_agg({RECORDINGS}) FILTER (
           WHERE d.id IS NULL AND NOT coalesce({_IMMEDIATE},false)
       ) AS _recordings
FROM fortunes f LEFT JOIN draws d ON d.event_id=f.event_id AND d.fortune_id=f.id
WHERE f.event_id=e.id
"""


def recording_counts(row: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(row)
    result.update(ready=0, pending=0, failed=0)
    for candidates in result.pop("_recordings") or ():
        result[recording_state(candidates)] += 1
    return result


def with_stock(row: Mapping[str, Any]) -> dict[str, Any]:
    result = recording_counts(row)
    ready = result.pop("ready")
    result["remaining"] += ready
    result["total"] += ready
    return result


def stock(db, event_id):
    row = (
        db.execute(
            text(
                f"SELECT s.total,s.remaining,s._recordings FROM events e CROSS JOIN LATERAL ({STOCK_SQL}) s WHERE e.id=:e"
            ),
            {"e": event_id},
        )
        .mappings()
        .one()
    )
    return with_stock(row)
