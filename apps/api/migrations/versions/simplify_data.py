"""Remove obsolete settings once all requests use the simplified API."""

from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout = '5s';
        ALTER TABLE otp_challenges ALTER COLUMN reset_user_id SET NOT NULL,
            DROP COLUMN purpose;
        CREATE UNIQUE INDEX otp_pending_email ON otp_challenges(email)
            WHERE consumed_at IS NULL AND revoked_at IS NULL;
        ALTER TABLE groups DROP COLUMN default_target_count, DROP COLUMN default_source_mode;
        ALTER TABLE events DROP COLUMN writing_host_id, DROP COLUMN source_mode;
        ALTER TABLE users DROP COLUMN last_active_at;
    """)


def downgrade():
    raise RuntimeError(
        "Restore a verified snapshot to recover removed historical settings."
    )
