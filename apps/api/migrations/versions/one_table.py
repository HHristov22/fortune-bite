"""One primary banitsa per table. Preserve additional historical occasions."""

from alembic import op

revision = "0022"
down_revision = "0021"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE events ADD COLUMN legacy_extra boolean NOT NULL DEFAULT false;
        WITH ranked AS (
            SELECT id, row_number() OVER (PARTITION BY group_id ORDER BY
                CASE WHEN status IN ('open','scheduled') AND ends_at > now() THEN 0
                     WHEN status <> 'closed' AND (ends_at IS NULL OR ends_at > now()) THEN 1
                     ELSE 2 END, created_at DESC, id DESC) AS position
            FROM events
        )
        UPDATE events e SET legacy_extra=true FROM ranked r WHERE e.id=r.id AND r.position>1;
        CREATE UNIQUE INDEX events_one_primary ON events(group_id) WHERE NOT legacy_extra;

        -- Keep historical names. Active single-occasion tables use the table name.
        UPDATE events e SET title=g.name FROM groups g
        WHERE e.group_id=g.id AND NOT e.legacy_extra AND e.title<>g.name
          AND e.status<>'closed' AND (e.ends_at IS NULL OR e.ends_at>now())
          AND NOT EXISTS (SELECT FROM events x WHERE x.group_id=g.id AND x.legacy_extra);

        -- Existing empty tables can start writing without creating a second entity.
        INSERT INTO events(group_id,created_by,title,target_count,voice_id,model_revision,status,ends_at,writer_mode)
        SELECT g.id,m.user_id,g.name,1,g.default_voice_id,'unprepared','collecting',
               ((now() AT TIME ZONE 'Europe/Sofia')::date + 8)::timestamp AT TIME ZONE 'Europe/Sofia','review'
        FROM groups g JOIN memberships m ON m.group_id=g.id AND m.role='owner' AND m.status='active'
        WHERE g.archived_at IS NULL AND NOT EXISTS (SELECT FROM events e WHERE e.group_id=g.id)
          AND NOT EXISTS (SELECT FROM archived_occasions a WHERE a.group_id=g.id);
    """)


def downgrade():
    op.execute(
        "DROP INDEX events_one_primary; ALTER TABLE events DROP COLUMN legacy_extra;"
    )
