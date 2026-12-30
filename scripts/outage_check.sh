#!/bin/sh
# Only this disposable container may be migrated, pruned or stopped.
set -eu
cd "$(dirname "$0")/../apps/api"
unset VERCEL VERCEL_ENV DATABASE_URL DATABASE_URL_UNPOOLED
export PYTHON_DOTENV_DISABLED=1 APP_ENV=development APP_ORIGIN=http://localhost:5189
export POSTGRES_HOST=127.0.0.1 POSTGRES_USER=postgres
name="fb_outage_$$"
POSTGRES_PASSWORD=$(python3 -I -c 'import secrets; print(secrets.token_urlsafe(32))')
export POSTGRES_PASSWORD POSTGRES_DB="$name"
cid=$(docker run --rm -d -e POSTGRES_PASSWORD -e POSTGRES_DB -p 127.0.0.1::5432 postgres:17)
trap 'docker stop "$cid" >/dev/null 2>&1 || true' EXIT
for attempt in $(seq 1 30); do
    if docker exec "$cid" pg_isready -h 127.0.0.1 -U postgres -d "$name" >/dev/null; then
        uv run --locked --no-env-file python -I ../../scripts/outage_check.py "$cid" "$name"
        exit 0
    fi
    sleep 1
done
echo "Temporary PostgreSQL did not become ready" >&2
exit 1
