"""Per-occasion writing permissions, independent of drawing eligibility."""

from pathlib import Path

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.get_bind().exec_driver_sql(Path(__file__).with_suffix(".sql").read_text())


def downgrade():
    op.drop_table("event_writers")
    op.drop_column("events", "writing_host_id")
    op.drop_column("events", "writer_mode")
