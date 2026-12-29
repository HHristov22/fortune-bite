"""Check the migration graph against API readiness without opening a database."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from presentation.routers.operations import SUPPORTED_REVISIONS


def test_api_accepts_the_deployable_schema():
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    scripts = ScriptDirectory.from_config(config)
    heads = scripts.get_heads()
    # Deployment runs "alembic upgrade head", which needs one unambiguous target.
    assert len(heads) == 1, heads
    assert heads[0] in SUPPORTED_REVISIONS
    # An API may also support older schemas during a staged rollout.
    assert SUPPORTED_REVISIONS <= {step.revision for step in scripts.walk_revisions()}
