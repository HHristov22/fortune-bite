"""Store the chosen avatar. Existing profiles get a stable selection from their UUID."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("ALTER TABLE users ADD COLUMN avatar_id smallint")
    op.execute("UPDATE users SET avatar_id = 1 + mod(get_byte(uuid_send(id), 0), 20)")
    op.execute("""ALTER TABLE users ALTER COLUMN avatar_id SET NOT NULL,
        ADD CONSTRAINT users_avatar_range CHECK (avatar_id BETWEEN 1 AND 20)""")


def downgrade():
    op.drop_column("users", "avatar_id")
