"""Delay failed object deletions and checkpoint storage traversal."""

from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE retired_objects
            ADD COLUMN attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            ADD COLUMN retry_after timestamptz NOT NULL DEFAULT now();
        CREATE INDEX retired_due ON retired_objects(retry_after,queued_at);
        ALTER TABLE maintenance_runs ADD COLUMN scan_cursor text;
    """)


def downgrade():
    op.execute("""
        ALTER TABLE maintenance_runs DROP COLUMN scan_cursor;
        DROP INDEX retired_due;
        ALTER TABLE retired_objects DROP COLUMN attempts, DROP COLUMN retry_after;
    """)
