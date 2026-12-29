#!/bin/sh
# Exercise a real PostgreSQL outage without stopping the application's database.
set -eu
cd "$(dirname "$0")/../apps/api"
export POSTGRES_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
export POSTGRES_HOST=127.0.0.1 POSTGRES_USER=postgres POSTGRES_DB=postgres
cid=$(docker run --rm -d -e POSTGRES_PASSWORD -p 127.0.0.1::5432 postgres:17)
trap 'docker stop "$cid" >/dev/null 2>&1 || true' EXIT
export POSTGRES_PORT=$(docker port "$cid" 5432/tcp | cut -d: -f2)
export APP_ENV=development
for attempt in $(seq 1 30); do
    docker exec "$cid" pg_isready -h 127.0.0.1 -U postgres >/dev/null && break
    sleep 1
done
uv run alembic upgrade head
uv run alembic upgrade head
uv run python - "$cid" <<'PY'
import subprocess
import sys
import time
from fastapi.testclient import TestClient
from main import app
from data.jobs.maintenance import prune

with TestClient(app) as c:
    prune()
    assert c.get("/api/v1/ready").status_code == 200
    subprocess.run(["docker","stop",sys.argv[1]],check=True,stdout=subprocess.DEVNULL)
    start=time.monotonic()
    assert c.get("/api/v1/health").status_code == 200
    assert c.get("/api/v1/ready").status_code == 503
    print("Offline health=200, ready=503, elapsed ms",round((time.monotonic()-start)*1000))
PY
