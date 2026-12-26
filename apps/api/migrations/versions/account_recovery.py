"""Isolate password resets and allow irreversible author anonymization."""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.execute("""
        ALTER TABLE otp_challenges DROP CONSTRAINT otp_challenges_purpose_check,
          ADD COLUMN reset_user_id uuid REFERENCES users (id) ON DELETE CASCADE,
          ADD CONSTRAINT otp_challenges_purpose_check CHECK (
            purpose IN ('login','register','reset') AND
            ((purpose='reset') = (reset_user_id IS NOT NULL))
          );
        ALTER TABLE users DROP CONSTRAINT users_username_check,
          ADD CONSTRAINT users_username_check CHECK (
            username ~ '^[a-z]{3}[0-9]{4}$' OR
            (disabled_at IS NOT NULL AND username='deleted-' || id::text)
          );
        ALTER TABLE fortunes DROP CONSTRAINT fortunes_check,
          ADD CONSTRAINT fortunes_check CHECK (
            (author_id IS NOT NULL AND builtin_id IS NULL) OR
            (author_id IS NULL AND author_username IS NULL AND builtin_id IS NOT NULL)
          );
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION snapshot_fortune_author() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP='UPDATE' THEN
                IF (NEW.group_id, NEW.event_id, NEW.author_id, NEW.builtin_id)
                    IS DISTINCT FROM
                   (OLD.group_id, OLD.event_id, OLD.author_id, OLD.builtin_id)
                   OR (NEW.author_username IS DISTINCT FROM OLD.author_username AND
                      (NEW.author_username IS NOT NULL OR NOT EXISTS (
                        SELECT 1 FROM users WHERE id=OLD.author_id AND disabled_at IS NOT NULL
                      ))) THEN
                    RAISE EXCEPTION 'Immutable fortune origin' USING ERRCODE='23514';
                END IF;
            ELSIF NEW.author_id IS NOT NULL THEN
                SELECT u.username INTO NEW.author_username
                FROM memberships m JOIN users u ON u.id=m.user_id
                WHERE m.group_id=NEW.group_id AND m.user_id=NEW.author_id
                  AND m.status='active' AND u.disabled_at IS NULL
                FOR SHARE OF m,u;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Invalid author' USING ERRCODE='23514';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$;
    """)


def downgrade():
    raise RuntimeError("Deleted identities must not be reconstructed on rollback.")
