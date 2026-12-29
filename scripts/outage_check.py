"""Run the outage probe in the API environment prepared by outage_check.sh."""

import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

LOOPBACK = "127.0.0.1"


def published_port(binding: str) -> int:
    match = re.fullmatch(r"127\.0\.0\.1:([1-9][0-9]{0,4})", binding.strip())
    if not match or int(match[1]) > 65535:
        raise RuntimeError("Expected one loopback-only PostgreSQL port")
    return int(match[1])


def verify_target(runtime, name: str, port: int, system_id: str) -> None:
    # Validate both URLs before opening even a read-only connection.
    if not runtime.local or not re.fullmatch(r"fb_outage_[0-9]+", name):
        raise RuntimeError("Expected the temporary outage database")
    for url in (runtime.engine.url, runtime.database_url(direct=True)):
        if (
            url.host != LOOPBACK
            or url.port != port
            or url.database != name
            or url.username != "postgres"
            or url.query
        ):
            raise RuntimeError("Refusing to use a different PostgreSQL target")

    # The server sees its internal port, not the published Docker port.
    with runtime.engine.connect() as conn:
        actual = conn.exec_driver_sql(
            "SELECT current_database(), system_identifier::text FROM pg_control_system()"
        ).one()
        if tuple(actual) != (name, system_id):
            raise RuntimeError("PostgreSQL does not belong to the outage container")


def run(cid: str, name: str) -> None:
    port = published_port(
        subprocess.check_output(["docker", "port", cid, "5432/tcp"], text=True)
    )
    # libpq can override the address independently of the SQLAlchemy URL.
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    os.environ.update(
        POSTGRES_PORT=str(port),
        PGHOSTADDR=LOOPBACK,
        INVITE_PEPPER=secrets.token_urlsafe(32),
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/api"))

    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient

    from data.database import runtime

    system_id = subprocess.check_output(
        [
            "docker",
            "exec",
            cid,
            "psql",
            "-XAt",
            "-U",
            "postgres",
            "-d",
            name,
            "-c",
            "SELECT system_identifier FROM pg_control_system()",
        ],
        text=True,
    ).strip()
    verify_target(runtime, name, port, system_id)
    config = Config(Path(__file__).resolve().parents[1] / "apps/api/alembic.ini")
    command.upgrade(config, "head")
    command.upgrade(config, "head")

    from data.jobs.maintenance import prune
    from main import app

    with TestClient(app) as client:
        verify_target(runtime, name, port, system_id)
        prune()
        if client.get("/api/v1/ready").status_code != 200:
            raise RuntimeError("API not ready before outage")
        subprocess.run(["docker", "stop", cid], check=True, stdout=subprocess.DEVNULL)
        start = time.monotonic()
        health = client.get("/api/v1/health").status_code
        ready = client.get("/api/v1/ready").status_code
        if (health, ready) != (200, 503):
            raise RuntimeError(f"Unexpected outage response: {health=}, {ready=}")
        print(
            "Offline health=200, ready=503, elapsed ms",
            round((time.monotonic() - start) * 1000),
        )


if __name__ == "__main__":
    # prune() also processes the object deletion queue. Use disposable storage.
    with TemporaryDirectory() as audio:
        os.environ.update(STORAGE_BACKEND="local", AUDIO_DIR=audio)
        run(*sys.argv[1:])
