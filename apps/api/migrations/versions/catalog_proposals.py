"""Preserve the origin of catalog suggestions through moderation."""

from alembic import op

revision = "0023"
down_revision = "0022"


def upgrade():
    # Earlier suggestions are manual even if their text happens to match a catalog entry.
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE fortune_proposals
            ADD COLUMN builtin_id uuid REFERENCES builtin_fortunes(id);
        CREATE UNIQUE INDEX proposals_by_builtin ON fortune_proposals(builtin_id,event_id)
            WHERE builtin_id IS NOT NULL;
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM fortune_proposals WHERE builtin_id IS NOT NULL) THEN
                RAISE EXCEPTION 'Resolve catalog proposals before downgrading';
            END IF;
        END $$;
        ALTER TABLE fortune_proposals DROP COLUMN builtin_id;
    """)
