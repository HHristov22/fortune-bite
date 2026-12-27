"""Replace per-author lists with approval before admission to the tray."""

from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade():
    # A formerly restricted event must never silently become open to all.
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE events DROP CONSTRAINT events_writer_mode_check;
        UPDATE events SET writer_mode='review', version=version+1
        WHERE writer_mode IN ('self','selected');
        ALTER TABLE events ALTER COLUMN writer_mode SET DEFAULT 'review',
            ADD CONSTRAINT events_writer_mode_check CHECK (writer_mode IN ('review','all'));
        DROP TABLE event_writers;

        CREATE TABLE fortune_proposals (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            event_id uuid NOT NULL,
            group_id uuid NOT NULL,
            user_id uuid NOT NULL,
            display_text text NOT NULL CHECK (char_length(btrim(display_text)) BETWEEN 1 AND 400),
            spoken_text text CHECK (char_length(btrim(spoken_text)) BETWEEN 1 AND 400),
            normalized_key text NOT NULL CHECK (char_length(normalized_key) BETWEEN 1 AND 500),
            created_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (event_id,group_id) REFERENCES events(id,group_id) ON DELETE CASCADE,
            FOREIGN KEY (group_id,user_id) REFERENCES memberships(group_id,user_id),
            UNIQUE(event_id,normalized_key)
        );
        CREATE INDEX proposals_by_member ON fortune_proposals(group_id,user_id);
    """)


def downgrade():
    raise RuntimeError(
        "Restore a validated snapshot to recover the former author lists."
    )
