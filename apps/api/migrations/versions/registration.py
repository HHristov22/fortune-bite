"""Require complete new profiles and keep addresses only on accounts."""

from alembic import op

revision = "0016"
down_revision = "0015"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE users
          ADD COLUMN gender text CHECK (gender IN ('male','female')),
          ADD COLUMN email_verified boolean NOT NULL DEFAULT false;
        -- All non-null addresses in 0015 were verified before registration.
        UPDATE users SET email_verified=true WHERE email IS NOT NULL AND disabled_at IS NULL;
        DO $$
        DECLARE recovery_constraint text;
        BEGIN
            SELECT c.conname INTO STRICT recovery_constraint
            FROM pg_constraint c
            JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=ANY(c.conkey)
            WHERE c.conrelid='users'::regclass AND c.contype='c' AND a.attname='recovery_key_digest';
            EXECUTE format('ALTER TABLE users DROP CONSTRAINT %I', recovery_constraint);
        END $$;
        ALTER TABLE users ADD CONSTRAINT recovery_method CHECK (
            (NOT email_verified OR email IS NOT NULL)
            AND (recovery_key_digest IS NULL OR
              (NOT email_verified AND octet_length(recovery_key_digest)=32))
        );

        -- Existing users fill in missing values themselves. Never infer gender
        -- from a name or avatar. Deactivated profiles are still anonymised.
        CREATE FUNCTION check_registration() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.disabled_at IS NULL AND (NEW.email IS NULL OR NEW.gender IS NULL)
                AND (TG_OP='INSERT' OR OLD.disabled_at IS NOT NULL
                  OR (NEW.email IS NULL AND OLD.email IS NOT NULL)
                  OR (NEW.gender IS NULL AND OLD.gender IS NOT NULL)) THEN
                RAISE EXCEPTION 'Missing registration details' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER require_registration BEFORE INSERT OR UPDATE OF email,gender,disabled_at
          ON users FOR EACH ROW EXECUTE FUNCTION check_registration();

        UPDATE otp_challenges c SET revoked_at=now() FROM users u
          WHERE c.reset_user_id=u.id AND c.email IS DISTINCT FROM u.email
            AND c.revoked_at IS NULL AND c.consumed_at IS NULL;
        ALTER TABLE otp_challenges DROP COLUMN email;
        CREATE UNIQUE INDEX otp_pending_user ON otp_challenges(reset_user_id)
            WHERE consumed_at IS NULL AND revoked_at IS NULL;
    """)


def downgrade():
    raise RuntimeError(
        "Restore a verified snapshot to recover the earlier address and key rules."
    )
