"""One-day invitations and transaction-safe inbox notifications."""

from alembic import op

revision = "0017"
down_revision = "0016"


def upgrade():
    # Keep already issued codes' original limits. New codes have no usage cap.
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE invites ALTER COLUMN expires_at SET DEFAULT (now()+interval '24 hours');
        ALTER TABLE personal_invites ALTER COLUMN expires_at SET DEFAULT (now()+interval '24 hours');

        CREATE FUNCTION signal_inbox_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP='DELETE' THEN
                IF OLD.status='pending' THEN
                    PERFORM pg_notify('fortunebite_inbox', OLD.user_id::text);
                END IF;
            ELSE
                PERFORM pg_notify('fortunebite_inbox', NEW.user_id::text);
            END IF;
            RETURN NULL;
        END $$;

        CREATE TRIGGER inbox_change
            AFTER INSERT OR UPDATE OF status OR DELETE ON personal_invites
            FOR EACH ROW EXECUTE FUNCTION signal_inbox_change();
    """)


def downgrade():
    op.execute("""
        DROP TRIGGER inbox_change ON personal_invites;
        DROP FUNCTION signal_inbox_change();
        ALTER TABLE personal_invites ALTER COLUMN expires_at DROP DEFAULT;
        ALTER TABLE invites ALTER COLUMN expires_at DROP DEFAULT;
    """)
