#!/bin/sh
# A fresh database inside the loopback-only tmpfs service for each test run.
set -eu
cd "$(dirname "$0")/.."
docker compose up -d --no-recreate --wait db mailpit
port=$(docker compose port db 5432)
case "$port" in 127.0.0.1:*) ;; *) exit 1 ;; esac
name="fb_qa_$$"
audio=$(mktemp -d)
container() {
  docker compose exec -T db sh -eu -c "$1" sh "$name"
}
cleanup() {
  rm -rf "$audio"
  container 'dropdb -U "$POSTGRES_USER" "$1"'
}
container 'createdb -U "$POSTGRES_USER" "$1"'
trap cleanup EXIT
(
  cd apps/api
  unset VERCEL VERCEL_ENV DATABASE_URL DATABASE_URL_UNPOOLED
  export PGHOSTADDR=127.0.0.1 POSTGRES_PORT="${port##*:}" MAIL_BACKEND=mailpit LOCAL_GMAIL_ENABLED=0 GMAIL_USER= GMAIL_APP_PASSWORD=
  export POSTGRES_DB="$name" APP_ENV=development POSTGRES_HOST=127.0.0.1
  export FEEDBACK_TO_EMAIL=feedback@example.test STORAGE_BACKEND=local AUDIO_DIR="$audio" SMTP_HOST=127.0.0.1
  uv run --locked python -c 'from data.database.runtime import local,engine,env; assert local and engine.url.database==env["POSTGRES_DB"] and engine.url.host=="127.0.0.1"'
  uv run --locked alembic upgrade head
  uv run --locked python -m catalog
  if [ "${1:-}" = restore ]; then
    uv run --locked alembic upgrade head
    QA_RESTORE_DB="$name" sh ../../scripts/restore_check.sh
    exit
  fi
  if [ "${1:-}" = benchmark ]; then
    container 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -c "CREATE TABLE qa_benchmark_probe(id int)"'
    uv run --locked python ../../scripts/benchmark.py --qa "$name"
    exit
  fi
  if [ "${1:-}" != browser ] && [ "${1:-}" != firefox ]; then
    uv run --locked pytest "$@"
    exit
  fi
  mode=$1
  shift
  export APP_ORIGIN=http://localhost:5190 FB_ISOLATED_BROWSER=1
  if [ "${E2E_VOICE:-0}" = 1 ]; then
    uv run --locked python -c "from data.jobs.audio import samples; samples()"
  fi
  .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8019 --no-access-log &
  server=$!
  jobs="$!"
  trap 'kill $jobs 2>/dev/null || true; wait 2>/dev/null || true' EXIT
  if [ "${E2E_VOICE:-0}" = 1 ]; then
    .venv/bin/python -m audio_worker run &
    jobs="$jobs $!"
  fi
  curl -fsS --retry 10 --retry-connrefused --retry-delay 1 http://127.0.0.1:8019/api/v1/ready
  kill -0 "$server"
  cd ../web
  if [ "$mode" = firefox ]; then
    sh tests/firefox-linux.sh "$@"
  else
    npm run e2e -- "$@"
  fi
)
