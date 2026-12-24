"""Preserve existing accounts and require proof of email for first password."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute(
        "ALTER TABLE users ADD COLUMN password_hash text, ADD COLUMN last_active_at timestamptz"
    )
    op.execute(
        "UPDATE otp_challenges SET revoked_at=now() WHERE consumed_at IS NULL AND revoked_at IS NULL"
    )
    op.execute(
        "UPDATE sessions SET expires_at=last_seen_at+interval '168 hours' WHERE revoked_at IS NULL"
    )


def downgrade():
    raise RuntimeError("Restore a protected backup to roll back credentials.")
