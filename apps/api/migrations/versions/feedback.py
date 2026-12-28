"""Two short-lived delivery receipts per feedback submission."""

from alembic import op

revision = "0024"
down_revision = "0023"


def upgrade():
    op.execute("""
        CREATE TABLE feedback_outbox (
            submission bytea NOT NULL,
            audience text NOT NULL CHECK (audience IN ('owner','sender')),
            fingerprint bytea NOT NULL,
            reference text NOT NULL,
            backend text NOT NULL CHECK (backend IN ('mailpit','gmail','resend')),
            recipient text,
            payload jsonb,
            created_at timestamptz NOT NULL DEFAULT now(),
            due_at timestamptz DEFAULT now(),
            attempts smallint NOT NULL DEFAULT 0,
            state text NOT NULL DEFAULT 'pending'
                CHECK (state IN ('pending','sending','sent','failed','unknown')),
            PRIMARY KEY (submission,audience),
            UNIQUE (reference,audience),
            CHECK ((state IN ('pending','sending')) = (due_at IS NOT NULL)),
            CHECK ((recipient IS NULL) = (due_at IS NULL)),
            CHECK ((payload IS NULL) = (due_at IS NULL))
        );
        CREATE INDEX feedback_due ON feedback_outbox(due_at) WHERE due_at IS NOT NULL;
    """)


def downgrade():
    op.execute("""
        LOCK TABLE feedback_outbox IN ACCESS EXCLUSIVE MODE;
        DO $$ BEGIN
          IF EXISTS (SELECT FROM feedback_outbox WHERE due_at IS NOT NULL) THEN
            RAISE EXCEPTION 'Finish feedback deliveries first';
          END IF;
        END $$;
        DROP TABLE feedback_outbox;
    """)
