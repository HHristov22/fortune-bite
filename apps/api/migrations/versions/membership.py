"""All active members draw. Preserve provenance for past draws."""

from pathlib import Path

from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade():
    op.get_bind().exec_driver_sql(Path(__file__).with_suffix(".sql").read_text())


def downgrade():
    raise RuntimeError(
        "Previous per-event lists cannot be inferred. Restore the verified snapshot."
    )
