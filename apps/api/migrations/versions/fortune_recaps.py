"""One private delivery per member at the scheduled end of a published event."""

from alembic import op

revision = "0028"
down_revision = "0027"


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE memberships ADD COLUMN rejoined_at timestamptz;
        ALTER TABLE events ADD COLUMN recap_pending boolean NOT NULL DEFAULT false;
        -- Never announce old results, even if the closing worker was offline.
        UPDATE events SET recap_pending=true
          WHERE status <> 'closed' AND (ends_at IS NULL OR ends_at > now());
        ALTER TABLE events ALTER COLUMN recap_pending SET DEFAULT true;
        CREATE INDEX recap_events_due ON events(ends_at,id)
          WHERE recap_pending AND status='closed' AND closed_at=ends_at;

        CREATE TABLE recap_outbox (
            event_id uuid NOT NULL,
            group_id uuid NOT NULL,
            user_id uuid NOT NULL,
            delivery_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
            PRIMARY KEY (event_id,user_id),
            FOREIGN KEY (event_id,group_id) REFERENCES events(id,group_id) ON DELETE CASCADE,
            FOREIGN KEY (group_id,user_id) REFERENCES memberships(group_id,user_id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            due_at timestamptz DEFAULT now(),
            backend text CHECK (backend IN ('gmail','resend','mailpit')),
            attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            state text NOT NULL DEFAULT 'pending'
              CHECK (state IN ('pending','sending','sent','failed','unknown','cancelled')),
            CHECK ((state IN ('pending','sending')) = (due_at IS NOT NULL)),
            CHECK (attempts=0 OR backend IS NOT NULL)
        );
        CREATE INDEX recap_due ON recap_outbox(due_at,event_id,delivery_id)
            WHERE due_at IS NOT NULL;
    """)


def downgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        LOCK TABLE recap_outbox IN ACCESS EXCLUSIVE MODE;
        DO $$ BEGIN
            IF EXISTS (SELECT FROM recap_outbox WHERE due_at IS NOT NULL) THEN
                RAISE EXCEPTION 'Finish pending recap deliveries before downgrade';
            END IF;
        END $$;
        DROP TABLE recap_outbox;
        ALTER TABLE events DROP COLUMN recap_pending;
        ALTER TABLE memberships DROP COLUMN rejoined_at;
    """)
