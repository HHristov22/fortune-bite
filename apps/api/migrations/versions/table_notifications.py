"""Signal committed table changes through the existing private inbox listener."""

from alembic import op

revision = "0027"
down_revision = "0026"


def upgrade():
    # Identical recipient/scope pairs coalesce within a PostgreSQL transaction.
    # No names, invitation codes, table identifiers or content in the payload.
    op.execute("""
        SET LOCAL lock_timeout='5s';
        CREATE FUNCTION signal_table_change() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            gid uuid;
        BEGIN
            IF TG_TABLE_NAME = 'memberships' THEN
                IF TG_OP = 'DELETE' THEN
                    PERFORM pg_notify('fortunebite_inbox', OLD.user_id::text || '|access');
                    RETURN NULL;
                END IF;
                PERFORM pg_notify('fortunebite_inbox', NEW.user_id::text || '|access');
                gid := NEW.group_id;
            ELSIF TG_TABLE_NAME = 'events' THEN
                IF TG_OP = 'DELETE' THEN
                    gid := OLD.group_id;
                ELSE
                    gid := NEW.group_id;
                END IF;
            ELSIF TG_TABLE_NAME = 'groups' THEN
                gid := NEW.id;
            ELSIF TG_TABLE_NAME = 'users' THEN
                PERFORM pg_notify('fortunebite_inbox', peers.user_id::text || '|tables')
                FROM memberships mine JOIN memberships peers USING (group_id)
                WHERE mine.user_id = NEW.id AND mine.status = 'active' AND peers.status = 'active';
                RETURN NULL;
            ELSE
                SELECT group_id INTO gid FROM events WHERE id = NEW.event_id;
            END IF;
            PERFORM pg_notify('fortunebite_inbox', user_id::text || '|tables')
            FROM memberships WHERE group_id = gid AND status = 'active';
            RETURN NULL;
        END $$;

        CREATE TRIGGER notify_membership AFTER INSERT OR UPDATE OF role, status OR DELETE ON memberships
            FOR EACH ROW EXECUTE FUNCTION signal_table_change();
        CREATE TRIGGER notify_group AFTER UPDATE OF name, archived_at ON groups
            FOR EACH ROW EXECUTE FUNCTION signal_table_change();
        CREATE TRIGGER notify_event AFTER INSERT OR UPDATE OF version OR DELETE ON events
            FOR EACH ROW EXECUTE FUNCTION signal_table_change();
        CREATE TRIGGER notify_draw AFTER INSERT ON draws
            FOR EACH ROW EXECUTE FUNCTION signal_table_change();
        CREATE TRIGGER notify_recording AFTER UPDATE OF status ON audio_assets
            FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status AND NEW.status <> 'obsolete')
            EXECUTE FUNCTION signal_table_change();
        CREATE TRIGGER notify_profile AFTER UPDATE OF avatar_id, gender, first_name, last_name ON users
            FOR EACH ROW EXECUTE FUNCTION signal_table_change();
    """)


def downgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        DROP TRIGGER notify_profile ON users;
        DROP TRIGGER notify_recording ON audio_assets;
        DROP TRIGGER notify_draw ON draws;
        DROP TRIGGER notify_event ON events;
        DROP TRIGGER notify_group ON groups;
        DROP TRIGGER notify_membership ON memberships;
        DROP FUNCTION signal_table_change();
    """)
