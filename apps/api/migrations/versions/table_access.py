"""Allow email-free accounts, simplify table membership and close at midnight."""

from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade():
    op.execute("""
        ALTER TABLE users ALTER COLUMN email DROP NOT NULL,
          ADD COLUMN recovery_key_digest bytea
            CHECK (recovery_key_digest IS NULL OR
              (email IS NULL AND octet_length(recovery_key_digest) = 32));
        UPDATE otp_challenges SET revoked_at=now() WHERE purpose IN ('login','register')
          AND consumed_at IS NULL AND revoked_at IS NULL;

        UPDATE events e SET writing_host_id=m.user_id, version=e.version+1
        FROM memberships m WHERE e.group_id=m.group_id AND m.role='owner'
          AND e.status<>'closed' AND e.writer_mode='self'
          AND coalesce(e.writing_host_id,e.created_by)<>m.user_id;
        UPDATE memberships SET role='member',updated_at=now() WHERE role='admin';
        ALTER TABLE memberships DROP CONSTRAINT memberships_role_check,
          ADD CONSTRAINT memberships_role_check CHECK(role IN ('owner','member'));

        -- Preserve the calendar day and don't reopen past events or add a day
        -- to deadlines already expressed as exclusive midnight.
        UPDATE events SET timezone='Europe/Sofia', version=version+1,
          ends_at=(((ends_at - interval '1 microsecond') AT TIME ZONE 'Europe/Sofia')::date + 1)::timestamp
            AT TIME ZONE 'Europe/Sofia'
        WHERE status<>'closed' AND ends_at>clock_timestamp();
    """)


def downgrade():
    raise RuntimeError(
        "Restore a verified snapshot to recover the previous contact and role rules."
    )
