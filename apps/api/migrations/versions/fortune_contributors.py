"""Track the person who selected a catalog item separately from its origin."""

from alembic import op

revision = "0030"
down_revision = "0029"


def upgrade():
    # Historical catalog pieces have no contributor. Never infer one from the host.
    # The existing membership FK and trigger validate and freeze the contributor.
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE fortunes DROP CONSTRAINT fortune_origin,
          ADD CONSTRAINT fortune_origin CHECK (author_id IS NOT NULL OR builtin_id IS NOT NULL);
    """)


def downgrade():
    op.execute("""
        SET LOCAL lock_timeout='5s';
        ALTER TABLE fortunes DROP CONSTRAINT fortune_origin,
          ADD CONSTRAINT fortune_origin CHECK ((author_id IS NULL) <> (builtin_id IS NULL));
    """)
