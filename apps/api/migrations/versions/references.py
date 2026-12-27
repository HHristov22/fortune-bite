"""Use live foreign keys, preserve personal texts on purge, retire all event audio."""

from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        CREATE OR REPLACE FUNCTION snapshot_fortune_author() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP='UPDATE' THEN
                IF (NEW.group_id,NEW.event_id,NEW.id,NEW.author_id,NEW.builtin_id)
                    IS DISTINCT FROM (OLD.group_id,OLD.event_id,OLD.id,OLD.author_id,OLD.builtin_id)
                   OR (NEW.display_text IS DISTINCT FROM OLD.display_text AND EXISTS(
                     SELECT FROM draws WHERE event_id=OLD.event_id AND fortune_id=OLD.id))
                THEN RAISE EXCEPTION 'Immutable origin or drawn text' USING ERRCODE='23514';
                END IF;
            ELSIF NEW.author_id IS NOT NULL THEN
                PERFORM 1 FROM memberships m JOIN users u ON u.id=m.user_id
                WHERE m.group_id=NEW.group_id AND m.user_id=NEW.author_id
                  AND m.status='active' AND u.disabled_at IS NULL FOR SHARE OF m,u;
                IF NOT FOUND THEN RAISE EXCEPTION 'Invalid author' USING ERRCODE='23514'; END IF;
            END IF;
            RETURN NEW;
        END $$;
        ALTER TABLE fortunes DROP CONSTRAINT fortunes_check, DROP COLUMN author_username,
          ADD CONSTRAINT fortune_origin CHECK ((author_id IS NULL) <> (builtin_id IS NULL));

        UPDATE builtin_fortunes SET normalized_key=encode(sha256(convert_to(normalized_key,'UTF8')),'hex');
        UPDATE fortunes SET normalized_key=encode(sha256(convert_to(normalized_key,'UTF8')),'hex');
        ALTER TABLE fortunes ADD CONSTRAINT fortune_digest CHECK (normalized_key ~ '^[0-9a-f]{64}$');
        ALTER TABLE builtin_fortunes ADD CONSTRAINT builtin_digest CHECK (normalized_key ~ '^[0-9a-f]{64}$');
        ALTER TABLE fortune_proposals ADD CONSTRAINT proposal_digest CHECK (normalized_key ~ '^[0-9a-f]{64}$');
    """)
    op.execute("""
        -- Only purged occasions need a label. Never infer a group ID from a name.
        CREATE TABLE archived_occasions (
            id uuid PRIMARY KEY,
            title text NOT NULL,
            group_id uuid REFERENCES groups(id) ON DELETE SET NULL,
            legacy_group_name text,
            CHECK (legacy_group_name IS NULL OR group_id IS NULL)
        );
        ALTER TABLE personal_fortunes RENAME COLUMN display_text TO archived_text;
        ALTER TABLE personal_fortunes ALTER COLUMN archived_text DROP NOT NULL,
            ADD COLUMN fortune_id uuid,
            ADD COLUMN archive_id uuid REFERENCES archived_occasions(id),
            ADD FOREIGN KEY(event_id,fortune_id) REFERENCES fortunes(event_id,id);
        INSERT INTO archived_occasions(id,title,legacy_group_name)
            SELECT DISTINCT ON(p.event_id) p.event_id,p.event_title,p.group_name
            FROM personal_fortunes p LEFT JOIN events e ON e.id=p.event_id
            WHERE e.id IS NULL ORDER BY p.event_id,p.drawn_at DESC,p.draw_id;
        UPDATE personal_fortunes p SET archive_id=p.event_id
            WHERE EXISTS(SELECT FROM archived_occasions o WHERE o.id=p.event_id);
        UPDATE personal_fortunes p SET fortune_id=d.fortune_id, archived_text=NULL
            FROM draws d JOIN fortunes f ON f.event_id=d.event_id AND f.id=d.fortune_id
            WHERE d.id=p.draw_id AND d.event_id=p.event_id AND d.user_id=p.recipient_id
              AND d.hidden_at IS NULL AND p.archived_text=f.display_text;
        ALTER TABLE personal_fortunes DROP COLUMN group_name, DROP COLUMN event_title,
            ADD CONSTRAINT memory_source CHECK (
              (fortune_id IS NOT NULL AND archived_text IS NULL AND archive_id IS NULL)
              OR (fortune_id IS NULL AND archived_text IS NOT NULL AND archive_id IS NOT NULL AND archive_id=event_id)
            );
        CREATE INDEX memory_piece ON personal_fortunes(event_id,fortune_id);
        CREATE INDEX memory_archive ON personal_fortunes(archive_id) WHERE archive_id IS NOT NULL;

        CREATE OR REPLACE FUNCTION save_personal_fortune() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO personal_fortunes(draw_id,recipient_id,event_id,fortune_id,drawn_at,source,author_id)
            SELECT NEW.id,NEW.user_id,NEW.event_id,f.id,NEW.drawn_at,
                CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END,u.id
            FROM fortunes f LEFT JOIN users u ON u.id=f.author_id AND u.disabled_at IS NULL
            WHERE f.event_id=NEW.event_id AND f.id=NEW.fortune_id;
            IF NOT FOUND THEN RAISE EXCEPTION 'No fortune for draw'; END IF;
            RETURN NEW;
        END $$;
        CREATE FUNCTION archive_memories() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (SELECT FROM personal_fortunes WHERE event_id=OLD.id) THEN
                INSERT INTO archived_occasions(id,title,group_id) VALUES(OLD.id,OLD.title,OLD.group_id);
                UPDATE personal_fortunes p SET archived_text=f.display_text,fortune_id=NULL,archive_id=OLD.id
                FROM fortunes f WHERE p.event_id=OLD.id AND f.event_id=OLD.id AND p.fortune_id=f.id;
            END IF;
            RETURN OLD;
        END $$;
        CREATE TRIGGER keep_memories BEFORE DELETE ON events FOR EACH ROW EXECUTE FUNCTION archive_memories();
        CREATE FUNCTION discard_unused_label() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM archived_occasions WHERE id=OLD.archive_id AND NOT EXISTS
                (SELECT FROM personal_fortunes WHERE archive_id=OLD.archive_id);
            RETURN NULL;
        END $$;
        CREATE TRIGGER forget_label AFTER DELETE ON personal_fortunes FOR EACH ROW
            WHEN (OLD.archive_id IS NOT NULL) EXECUTE FUNCTION discard_unused_label();
    """)
    op.execute("""
        CREATE FUNCTION queue_audio_delete() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO retired_objects(object_key) VALUES(OLD.object_key) ON CONFLICT DO NOTHING;
            RETURN NULL;
        END $$;
        CREATE TRIGGER retire_audio AFTER DELETE ON audio_assets FOR EACH ROW
            WHEN (OLD.object_key IS NOT NULL) EXECUTE FUNCTION queue_audio_delete();
        CREATE FUNCTION retire_closed_audio() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM audio_assets WHERE event_id=NEW.id;
            RETURN NULL;
        END $$;
        CREATE TRIGGER close_audio AFTER UPDATE OF status,ends_at ON events FOR EACH ROW
            WHEN (NEW.status='closed' OR NEW.ends_at<=clock_timestamp())
            EXECUTE FUNCTION retire_closed_audio();
        DELETE FROM audio_assets a USING events e WHERE a.event_id=e.id
            AND (e.status='closed' OR e.ends_at<=clock_timestamp());
    """)


def downgrade():
    raise RuntimeError("Restore a verified snapshot for the previous data model.")
