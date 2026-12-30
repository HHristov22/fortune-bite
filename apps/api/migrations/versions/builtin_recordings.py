"""Make the database authoritative for editable fortunes and their two recordings."""

import json
from functools import cache

from alembic import op

revision = "0029"
down_revision = "0028"


@cache
def _fold_map():
    # PostgreSQL 17 lacks casefold(). Freeze Python's non-identity mappings in
    # the database so direct SQL edits need neither PL/Python nor an extension.
    chars = map(chr, range(0x110000))
    return json.dumps({c: c.casefold() for c in chars if c.casefold() != c})


def upgrade():
    conn = op.get_bind()
    if conn.dialect.server_version_info >= (18,):
        fold = 'cleaned := casefold(cleaned COLLATE "pg_unicode_fast");'
    else:
        fold = f"""
            SELECT string_agg(coalesce($map${_fold_map()}$map$::jsonb ->> ch,ch),'' ORDER BY pos)
              INTO cleaned FROM unnest(string_to_array(cleaned,NULL)) WITH ORDINALITY t(ch,pos);
        """
    op.execute(
        r"""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE builtin_fortunes ADD COLUMN content_version bigint NOT NULL DEFAULT 1
            CHECK (content_version > 0);
        CREATE TABLE builtin_recordings (
            builtin_id uuid NOT NULL REFERENCES builtin_fortunes(id) ON DELETE CASCADE,
            voice_id text NOT NULL REFERENCES voices(id) CHECK (voice_id IN ('lora','yavor')),
            PRIMARY KEY (builtin_id,voice_id),
            object_key text UNIQUE CHECK (object_key ~ '^catalog-[a-f0-9]{64}\.[a-z0-9]+$'),
            duration_ms integer CHECK (duration_ms > 0),
            run_after timestamptz DEFAULT now(),
            attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            last_error_code text,
            check_only boolean NOT NULL DEFAULT false,
            status text GENERATED ALWAYS AS (
                CASE WHEN object_key IS NOT NULL THEN 'ready'
                     WHEN run_after IS NULL THEN 'failed' ELSE 'pending' END
            ) STORED,
            CHECK ((object_key IS NULL) = (duration_ms IS NULL)),
            CHECK (object_key IS NULL OR (run_after IS NULL AND last_error_code IS NULL))
        );
        CREATE INDEX builtin_recordings_due ON builtin_recordings(run_after,builtin_id)
            WHERE run_after IS NOT NULL;
        -- Index existing files without authorizing a new synthesis batch.
        INSERT INTO builtin_recordings(builtin_id,voice_id,check_only)
        SELECT b.id,v.id,true FROM builtin_fortunes b CROSS JOIN (VALUES ('lora'),('yavor')) v(id);

        CREATE FUNCTION prepare_builtin_text() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            whitespace constant text := U&'\0009\000a\000b\000c\000d\001c\001d\001e\001f\0020\0085\00a0\1680\2000\2001\2002\2003\2004\2005\2006\2007\2008\2009\200a\2028\2029\202f\205f\3000';
            cleaned text;
        BEGIN
            NEW.display_text := btrim(NEW.display_text,whitespace);
            IF TG_OP='UPDATE' AND NEW.display_text IS DISTINCT FROM OLD.display_text
                AND NEW.spoken_text IS NOT DISTINCT FROM OLD.spoken_text THEN
                -- A pronunciation override for the previous sentence must not leak into its replacement.
                NEW.spoken_text := NULL;
            END IF;
            NEW.spoken_text := nullif(btrim(NEW.spoken_text,whitespace),NEW.display_text);
            IF TG_OP='UPDATE' AND (NEW.display_text,NEW.spoken_text)
                    IS DISTINCT FROM (OLD.display_text,OLD.spoken_text) THEN
                NEW.content_version := OLD.content_version + 1;
            END IF;
            IF char_length(NEW.display_text) NOT BETWEEN 1 AND 400 OR NEW.spoken_text='' THEN
                RAISE EXCEPTION 'Invalid catalog text length' USING ERRCODE='23514';
            END IF;
            cleaned := regexp_replace(normalize(NEW.display_text,NFC),'['||whitespace||']+',' ','g');
            __FOLD__
            NEW.normalized_key := encode(sha256(convert_to(cleaned,'UTF8')),'hex');
            RETURN NEW;
        END $$;
        CREATE TRIGGER builtin_text BEFORE INSERT OR UPDATE OF display_text,spoken_text,normalized_key
            ON builtin_fortunes FOR EACH ROW EXECUTE FUNCTION prepare_builtin_text();

        CREATE FUNCTION refresh_builtin_recordings() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP='INSERT' OR coalesce(NEW.spoken_text,NEW.display_text)
                    IS DISTINCT FROM coalesce(OLD.spoken_text,OLD.display_text) THEN
                INSERT INTO builtin_recordings(builtin_id,voice_id)
                    VALUES (NEW.id,'lora'),(NEW.id,'yavor')
                ON CONFLICT (builtin_id,voice_id) DO UPDATE SET
                    object_key=NULL,duration_ms=NULL,run_after=now(),attempts=0,
                    last_error_code=NULL,check_only=false;
            END IF;
            RETURN NULL;
        END $$;
        CREATE TRIGGER builtin_readers AFTER INSERT OR UPDATE OF display_text,spoken_text
            ON builtin_fortunes FOR EACH ROW EXECUTE FUNCTION refresh_builtin_recordings();
    """.replace("__FOLD__", fold)
    )


def downgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        DROP TRIGGER builtin_readers ON builtin_fortunes;
        DROP FUNCTION refresh_builtin_recordings();
        DROP TRIGGER builtin_text ON builtin_fortunes;
        DROP FUNCTION prepare_builtin_text();
        DROP TABLE builtin_recordings;
        ALTER TABLE builtin_fortunes DROP COLUMN content_version;
    """)
