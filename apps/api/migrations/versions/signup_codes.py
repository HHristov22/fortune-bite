"""Allow a registration code before an account exists."""

from alembic import op

revision = "0025"
down_revision = "0024"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE otp_challenges
            ALTER COLUMN reset_user_id DROP NOT NULL,
            ADD COLUMN signup_binding bytea,
            ADD CONSTRAINT otp_one_target CHECK (
                (reset_user_id IS NOT NULL AND signup_binding IS NULL)
                OR (reset_user_id IS NULL AND signup_binding IS NOT NULL
                    AND octet_length(signup_binding)=32 AND release_binding IS NULL)
            );
        CREATE UNIQUE INDEX otp_pending_signup ON otp_challenges(signup_binding)
            WHERE signup_binding IS NOT NULL AND consumed_at IS NULL AND revoked_at IS NULL;
    """)


def downgrade():
    op.execute("""
        LOCK TABLE otp_challenges IN ACCESS EXCLUSIVE MODE;
        DO $$ BEGIN
            IF EXISTS (SELECT FROM otp_challenges WHERE signup_binding IS NOT NULL
                AND revoked_at IS NULL AND consumed_at IS NULL AND expires_at>now()) THEN
                RAISE EXCEPTION 'Wait for pending registration codes to expire';
            END IF;
        END $$;
        DELETE FROM otp_challenges WHERE signup_binding IS NOT NULL;
        ALTER TABLE otp_challenges DROP COLUMN signup_binding,
            ALTER COLUMN reset_user_id SET NOT NULL;
    """)
