"""Revoke recordings at close and drain the durable deletion queue after commit."""

import logging
import time

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import text

from data.audio import storage as store
from data.database import runtime as core


def _claim_deletions(batch):
    # Defer the next attempt in the same transaction as the claim. A crashed
    # caller therefore never holds a lock during I/O or loses the queued key.
    with core.engine.begin() as conn:
        return conn.scalars(
            text("""
            WITH due AS (
                SELECT object_key FROM retired_objects r
                WHERE retry_after<=now() AND NOT EXISTS
                  (SELECT FROM audio_assets WHERE object_key=r.object_key)
                ORDER BY retry_after,queued_at,object_key LIMIT :batch
                FOR UPDATE SKIP LOCKED
            )
            UPDATE retired_objects r SET attempts=attempts+1,
              retry_after=now()+least(60,1<<least(attempts,6))*interval '1 minute'
            FROM due WHERE r.object_key=due.object_key RETURNING r.object_key
            """),
            dict(batch=batch),
        ).all()


def flush_retired(*, strict=False, batch=500, seconds=10):
    """Retry only unconfirmed objects, letting later batches pass failed keys."""
    if not 1 <= batch <= 1000:
        raise ValueError("Invalid deletion batch size")
    deadline = time.monotonic() + seconds
    total = 0
    error: Exception | None = None
    while time.monotonic() < deadline:
        keys = _claim_deletions(batch)
        if not keys:
            break
        # Retire event references only. The catalog belongs to no individual event.
        deleted = [key for key in keys if store.CATALOG.fullmatch(key)]
        private = [key for key in keys if not store.CATALOG.fullmatch(key)]
        if private and store.local():
            for key in private:
                try:
                    store.delete(key)
                except OSError as exc:
                    error = exc
                else:
                    deleted.append(key)
        elif private:
            try:
                deleted.extend(store.delete_many(private))
            except (BotoCoreError, ClientError, OSError) as exc:
                error = exc
        if deleted:
            with core.engine.begin() as conn:
                total += conn.execute(
                    text("DELETE FROM retired_objects WHERE object_key=ANY(:keys)"),
                    {"keys": deleted},
                ).rowcount
        if len(deleted) != len(keys) and error is None:
            error = RuntimeError("Not all deletions were confirmed")
        if len(keys) < batch:
            break
    if strict and error is not None:
        raise error
    return total


def drain_after_close():
    """Best effort only. The scheduled worker retries any unconfirmed deletions."""
    try:
        flush_retired(strict=True)
    except Exception as exc:
        # Storage errors can contain private object keys. Log only the failure type.
        logging.getLogger("uvicorn.error").error(
            "audio_deletion_deferred error=%s", type(exc).__name__
        )


def expire_recordings(*, strict=True, seconds=10):
    with core.engine.begin() as conn:
        conn.execute(
            text("""
            UPDATE events SET status='closed',closed_at=ends_at,version=version+1,
              purge_after=ends_at+interval '2160 hours'
            WHERE status IN ('scheduled','open') AND ends_at<=clock_timestamp()
        """)
        )
        # Expired unpublished drafts stay readable to their authors, without audio.
        conn.execute(
            text("""
            DELETE FROM audio_assets a USING events e WHERE a.event_id=e.id
              AND (e.status='closed' OR e.ends_at<=clock_timestamp())
        """)
        )
    return flush_retired(strict=strict, seconds=seconds)
