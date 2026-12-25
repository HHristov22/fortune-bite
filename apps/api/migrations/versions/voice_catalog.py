"""Choose the public voice lineup independently of the model weights."""

from pathlib import Path

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.get_bind().exec_driver_sql(Path(__file__).with_suffix(".sql").read_text())


def downgrade():
    op.execute("""UPDATE voices SET active=true,
        label=CASE WHEN id LIKE 'woman%' THEN 'Жена ' ELSE 'Мъж ' END ||
              CASE WHEN id IN ('man','woman') THEN '1' ELSE right(id,1) END
        WHERE id IN ('woman','woman2','woman3','man','man2','man3')""")
