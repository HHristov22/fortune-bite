"""Revoke recordings at close and drain the durable deletion queue after commit."""

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import text

import audio_store as store
import core


def flush_retired(*, strict=False, batch=500):
    # The DB trigger records each doomed key before its last reference is lost.
    # Delete is idempotent and no connection stays checked out during storage I/O.
    with core.engine.connect() as conn:
        keys = conn.scalars(
            text("""
            SELECT object_key FROM retired_objects r
            WHERE NOT EXISTS (SELECT FROM audio_assets WHERE object_key=r.object_key)
            ORDER BY queued_at LIMIT :batch
        """),
            dict(batch=batch),
        ).all()
    if not keys:
        return 0
    deleted = []
    error = None
    if store.local():
        for key in keys:
            try:
                store.delete(key)
            except OSError as exc:
                error = exc
            else:
                deleted.append(key)
    else:
        try:
            deleted = store.delete_many(keys)
        except (BotoCoreError, ClientError, OSError) as exc:
            error = exc
    if deleted:
        with core.engine.begin() as conn:
            conn.execute(
                text("DELETE FROM retired_objects WHERE object_key=ANY(:keys)"),
                {"keys": deleted},
            )
    if strict and len(deleted) != len(keys):
        if error is not None:
            raise error
        raise RuntimeError("Not all deletions were confirmed")
    return len(deleted)


def expire_recordings():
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
    return flush_retired(strict=True)
