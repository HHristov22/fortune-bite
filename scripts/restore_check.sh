#!/bin/sh
# Local Compose only. Never restore over the running database.
set -eu
cd "$(dirname "$0")/.."
docker compose exec -T db sh -eu <<'INNER'
export PGUSER="$POSTGRES_USER"
target="restore_check_$$"
file=$(mktemp)
createdb "$target"
trap 'rm -f "$file"; dropdb "$target"' EXIT
pg_dump --format=custom --file="$file" "$POSTGRES_DB"
pg_restore --single-transaction --exit-on-error --no-owner --dbname="$target" "$file"
psql -X -v ON_ERROR_STOP=1 "$target" <<'SQL'
SELECT version_num FROM alembic_version;
SELECT count(*) AS active_catalog FROM builtin_fortunes WHERE active;
SELECT count(*) AS total_draws FROM draws;
DO $$
BEGIN
 IF (SELECT count(*) FROM builtin_fortunes WHERE active) <> 210 OR
    NOT EXISTS (SELECT FROM alembic_version WHERE version_num='0004') OR
    EXISTS (SELECT FROM users WHERE avatar_id IS NULL OR avatar_id NOT BETWEEN 1 AND 20) OR
    EXISTS (SELECT FROM draws GROUP BY event_id,fortune_id HAVING count(*)>1) THEN
    RAISE EXCEPTION 'Invalid restore';
 END IF;
END $$;
SQL
INNER
