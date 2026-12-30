"""Preserve the first recorded deadline, including on early closure."""

from alembic import op

revision = "0026"
down_revision = "0025"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        CREATE FUNCTION protect_event_deadline() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'A recorded deadline cannot change'
                USING ERRCODE = '23514', CONSTRAINT = 'event_deadline_fixed';
        END;
        $$;
        CREATE TRIGGER event_deadline_fixed AFTER UPDATE ON events
            FOR EACH ROW WHEN (OLD.ends_at IS NOT NULL AND NEW.ends_at IS DISTINCT FROM OLD.ends_at)
            EXECUTE FUNCTION protect_event_deadline();
    """)


def downgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        DROP TRIGGER event_deadline_fixed ON events;
        DROP FUNCTION protect_event_deadline();
    """)
