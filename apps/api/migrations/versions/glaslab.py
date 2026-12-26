"""Switch to GlasLab without changing allocations or publishing unfinished events."""

from pathlib import Path

from alembic import op
from sqlalchemy import text

from audio_identity import fingerprint

revision = "0006"
down_revision = "0005"


def migrate(conn):
    conn.exec_driver_sql(Path(__file__).with_suffix(".sql").read_text())
    # No HTTP calls in migration. Only queue nonexpired, prepared audio.
    query = text("""
        SELECT e.id AS event_id, f.id AS fortune_id, f.content_version, f.spoken_text,
               e.voice_id, e.model_revision, e.speed, e.melody
        FROM events e JOIN fortunes f ON f.event_id=e.id
        WHERE e.audio_mode='required' AND e.status NOT IN ('draft','collecting')
          AND coalesce(e.purge_after,e.ends_at + interval '2160 hours','infinity') > now()
    """)
    insert = text("""
        WITH assets AS (
            INSERT INTO audio_assets(event_id, fortune_id, fingerprint)
            SELECT * FROM unnest(CAST(:events AS uuid[]), CAST(:fortunes AS uuid[]), CAST(:fps AS text[]))
            RETURNING id
        )
        INSERT INTO jobs(asset_id) SELECT id FROM assets
    """)
    with conn.execute(query.execution_options(yield_per=500)) as rows:
        for batch in rows.mappings().partitions(500):
            conn.execute(
                insert,
                {
                    "events": [row.event_id for row in batch],
                    "fortunes": [row.fortune_id for row in batch],
                    "fps": [fingerprint(row) for row in batch],
                },
            )


def upgrade():
    migrate(op.get_bind())


def downgrade():
    raise RuntimeError("Restore a validated snapshot to roll back the voice migration.")
