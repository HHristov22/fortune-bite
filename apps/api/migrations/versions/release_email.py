"""Allow a mailbox holder to release only an unconfirmed address."""

from alembic import op

revision = "0020"
down_revision = "0019"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE otp_challenges ADD COLUMN release_binding bytea
            CHECK (release_binding IS NULL OR octet_length(release_binding)=32);
        DROP INDEX otp_pending_user;
        CREATE UNIQUE INDEX otp_pending_user ON otp_challenges(reset_user_id, (release_binding IS NOT NULL))
            WHERE consumed_at IS NULL AND revoked_at IS NULL;

        CREATE OR REPLACE FUNCTION check_registration() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.disabled_at IS NOT NULL THEN RETURN NEW; END IF;
            IF TG_OP='UPDATE' AND OLD.disabled_at IS NULL THEN
                IF (NEW.gender IS NOT NULL OR OLD.gender IS NULL)
                   AND (NEW.email IS NOT NULL OR OLD.email IS NULL OR
                        (NOT OLD.email_verified AND EXISTS (
                          SELECT FROM otp_challenges c WHERE c.reset_user_id=OLD.id
                            AND c.release_binding IS NOT NULL AND c.consumed_at=now()
                            AND c.revoked_at IS NULL AND c.expires_at>clock_timestamp()
                        ))) THEN RETURN NEW; END IF;
            END IF;
            IF NEW.email IS NULL OR NEW.gender IS NULL THEN
                RAISE EXCEPTION 'Missing registration details' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
    """)


def downgrade():
    raise RuntimeError(
        "Restore a validated snapshot to recover prior address requirements."
    )
