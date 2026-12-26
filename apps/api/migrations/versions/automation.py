"""Small bounded leases and durable outbox for retired MP3 objects."""

from pathlib import Path

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade():
    op.get_bind().exec_driver_sql(Path(__file__).with_suffix(".sql").read_text())


def downgrade():
    raise RuntimeError("Drain storage deletions before restoring an earlier snapshot")
