"""Allow API rollout before removing redundant data."""

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade():
    # 0013 revoked sign-in and signup codes. Let normal retention clear them
    # before deploying code that treats every challenge as a password reset.
    op.execute("""
        SET LOCAL lock_timeout = '5s';
        ALTER TABLE otp_challenges ALTER COLUMN purpose SET DEFAULT 'reset',
            ADD CONSTRAINT reset_only CHECK (purpose='reset' AND reset_user_id IS NOT NULL);
        ALTER TABLE groups ALTER COLUMN default_target_count SET DEFAULT 12,
            ALTER COLUMN default_source_mode SET DEFAULT 'mixed';
        ALTER TABLE events ALTER COLUMN source_mode SET DEFAULT 'mixed';
    """)


def downgrade():
    op.execute("""
        ALTER TABLE events ALTER COLUMN source_mode DROP DEFAULT;
        ALTER TABLE groups ALTER COLUMN default_source_mode DROP DEFAULT,
            ALTER COLUMN default_target_count DROP DEFAULT;
        ALTER TABLE otp_challenges ALTER COLUMN purpose DROP DEFAULT,
            DROP CONSTRAINT reset_only;
    """)
