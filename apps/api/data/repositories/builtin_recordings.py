"""Two current audio links per catalog entry, independent of event lifetimes."""

from datetime import datetime

from sqlalchemy import Connection, text

from data.audio import formats
from data.audio.jobs import CatalogReading, SynthesisRequest, is_leased
from data.projections import project_optional
from domain.policies.recordings import RecordingFailure, retry_decision


class DueRecording(CatalogReading):
    check_only: bool
    attempts: int
    reserved_until: datetime


def claim_link(conn: Connection) -> DueRecording | None:
    """Reserve one row. The shared storage-key lease also covers event workers."""
    adapter = formats.registry.current
    result = (
        conn.execute(
            text("""
        WITH due AS (
            SELECT r.builtin_id,r.voice_id,coalesce(b.spoken_text,b.display_text) AS spoken_text
            FROM builtin_recordings r JOIN builtin_fortunes b ON b.id=r.builtin_id
            JOIN voices v ON v.id=r.voice_id
            WHERE b.active AND v.active AND r.run_after<=now()
              AND (r.check_only OR NOT EXISTS (
                 SELECT FROM worker_leases WHERE task=:backoff AND expires_at>now()))
            ORDER BY r.run_after,r.builtin_id,r.voice_id LIMIT 1 FOR UPDATE OF r SKIP LOCKED
        )
        UPDATE builtin_recordings r SET run_after=clock_timestamp()+interval '2 minutes'
        FROM due WHERE r.builtin_id=due.builtin_id AND r.voice_id=due.voice_id
        RETURNING r.builtin_id,r.voice_id,due.spoken_text,1.00 AS speed,1.00 AS melody,
            :revision AS model_revision,r.check_only,r.attempts,r.run_after AS reserved_until
        """),
            {"revision": adapter.MODEL_REVISION, "backoff": adapter.BACKOFF_KEY},
        )
        .mappings()
        .first()
    )
    return project_optional(DueRecording, result)


def link_verified(
    conn: Connection, row: SynthesisRequest, key: str, duration: int
) -> None:
    """Lock only after I/O. Old event snapshots can never replace a newer reading."""
    adapter = formats.registry.current
    if row["model_revision"] != adapter.MODEL_REVISION:
        return
    if is_leased(row) and row["fingerprint"] != adapter.fingerprint(row):
        # Playback of legacy unprepared readings remains scoped to the old event.
        return
    conn.execute(
        text("""
        WITH matching AS (
            SELECT id FROM builtin_fortunes WHERE id=:builtin_id
            AND coalesce(spoken_text,display_text)=:spoken_text FOR SHARE
        )
        UPDATE builtin_recordings r SET object_key=:key,duration_ms=:duration,
            last_error_code=NULL,run_after=NULL,attempts=0,check_only=false
        FROM matching WHERE r.builtin_id=matching.id AND r.voice_id=:voice_id
            AND (r.object_key,r.duration_ms) IS DISTINCT FROM (:key,:duration)
        """),
        dict(row, key=key, duration=duration),
    )


def defer_link(conn: Connection, row: DueRecording, error: RecordingFailure) -> None:
    decision = retry_decision(error, row["attempts"], 4, jitter=0)
    conn.execute(
        text("""
        UPDATE builtin_recordings SET attempts=attempts+:increment,last_error_code=:code,
            run_after=CASE WHEN :failed THEN NULL ELSE now()+:delay*interval '1 second' END
        WHERE builtin_id=:builtin_id AND voice_id=:voice_id AND run_after=:reserved_until
        """),
        dict(
            row,
            increment=int(not decision.refund_attempt),
            code=error.code,
            failed=decision.failed,
            delay=decision.delay,
        ),
    )
