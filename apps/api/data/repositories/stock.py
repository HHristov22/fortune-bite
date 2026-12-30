"""One readiness decision for table counts, draws and personal playback links."""

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import TypedDict
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from data.audio import formats
from data.projections import Columns, ProjectionError, project
from domain.entities.recordings import AssetStatus, RecordingMetadata
from domain.entities.stock import Stock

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


class StoredAsset(TypedDict):
    """PostgreSQL JSON aggregate, before UUID and numeric conversion."""

    event_id: str
    fortune_id: str
    content_version: int
    voice_id: str
    model_revision: str
    spoken_text: str
    fingerprint: str
    object_key: str | None
    status: AssetStatus
    speed: str
    melody: str


class _Assets(TypedDict):
    assets: list[StoredAsset] | None


class _Batch(TypedDict):
    assets: list[list[StoredAsset] | None] | None


class RecordingCounts(TypedDict):
    ready: int
    failed: int
    pending: int


def recording_state(candidates: object) -> AssetStatus:
    return stored_recording_state(project(_Assets, {"assets": candidates})["assets"])


def stored_recording_state(candidates: Sequence[StoredAsset] | None) -> AssetStatus:
    """A missing file under repair is pending. Incompatible metadata cannot play."""
    failed = False
    for row in candidates or ():
        # Restore the same types and decimal precision as queue.versions().
        try:
            event_id, fortune_id = UUID(row["event_id"]), UUID(row["fortune_id"])
            speed, melody = Decimal(row["speed"]), Decimal(row["melody"])
        except (ValueError, InvalidOperation):
            raise ProjectionError(
                "Invalid recording identity or reading settings"
            ) from None
        version = RecordingMetadata(
            event_id=event_id,
            fortune_id=fortune_id,
            speed=speed,
            melody=melody,
            content_version=row["content_version"],
            spoken_text=row["spoken_text"],
            voice_id=row["voice_id"],
            model_revision=row["model_revision"],
            status=row["status"],
            fingerprint=row["fingerprint"],
            object_key=row["object_key"],
        )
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


def recording_counts(value: object) -> RecordingCounts:
    batch = project(_Batch, {"assets": value})
    counts = RecordingCounts(ready=0, failed=0, pending=0)
    for candidates in batch["assets"] or ():
        counts[stored_recording_state(candidates)] += 1
    return counts


class _Immediate(TypedDict):
    total: int
    remaining: int


def with_stock[T: Stock](contract: type[T], row: Columns) -> T:
    """Replace the private asset aggregate with validated counts in the target view."""
    result = dict(row)
    if (
        not {"_recordings", "total", "remaining"} <= result.keys()
        or {"failed", "pending"} & result.keys()
    ):
        raise ProjectionError("Unexpected stock columns")
    counts = recording_counts(result.pop("_recordings"))
    initial = project(
        _Immediate, {"total": result.pop("total"), "remaining": result.pop("remaining")}
    )
    stock = Stock(
        total=initial["total"] + counts["ready"],
        remaining=initial["remaining"] + counts["ready"],
        pending=counts["pending"],
        failed=counts["failed"],
    )
    return project(contract, {**result, **stock})


def stock(db: Session, event_id: UUID) -> Stock:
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
    return with_stock(Stock, row)
