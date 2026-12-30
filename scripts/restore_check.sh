#!/bin/sh
# Local Compose only. Never restore over the running database.
set -eu
cd "$(dirname "$0")/.."
if [ -n "${QA_RESTORE_DB:-}" ]; then
  case "$QA_RESTORE_DB" in fb_qa_[0-9]*) ;; *) exit 1 ;; esac
  set -- docker compose exec -T -e POSTGRES_DB="$QA_RESTORE_DB" db
elif [ "${QA_CONTAINER:-}" = "fortune-bite-qa" ]; then
  set -- docker exec -i fortune-bite-qa
else
  set -- docker compose exec -T db
fi
head=$(cd apps/api && uv run --locked python -c '
from alembic.config import Config
from alembic.script import ScriptDirectory
[revision] = ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
print(revision)
')
"$@" sh -seu -- "$head" <<'INNER'
export PGUSER="$POSTGRES_USER"
target="restore_check_$$"
file=$(mktemp)
createdb "$target"
trap 'rm -f "$file"; dropdb "$target"' EXIT
pg_dump --format=custom --file="$file" "$POSTGRES_DB"
pg_restore --single-transaction --exit-on-error --no-owner --dbname="$target" "$file"
restored=$(psql -XAt -v ON_ERROR_STOP=1 "$target" -c 'SELECT version_num FROM alembic_version')
if [ "$restored" != "$1" ]; then
  echo "Restored database does not match Alembic head $1" >&2
  exit 1
fi
catalog_counts() {
  psql -XAt -v ON_ERROR_STOP=1 "$1" -c 'SELECT count(*),count(*) FILTER(WHERE active),
    (SELECT count(object_key) FROM builtin_recordings) FROM builtin_fortunes'
}
before=$(catalog_counts "$POSTGRES_DB")
after=$(catalog_counts "$target")
if [ "$before" != "$after" ]; then
  echo 'Catalog counts differ after restore' >&2
  exit 1
fi
echo "Restored Alembic revision $restored"
psql -X -v ON_ERROR_STOP=1 "$target" <<'SQL'
SELECT count(*) AS active_catalog FROM builtin_fortunes WHERE active;
SELECT count(*) AS total_draws FROM draws;
DO $$
BEGIN
 IF EXISTS (SELECT FROM builtin_fortunes b LEFT JOIN builtin_recordings r ON r.builtin_id=b.id
        GROUP BY b.id HAVING count(r.voice_id)<>2) OR
    NOT EXISTS (SELECT FROM pg_trigger WHERE tgrelid='builtin_fortunes'::regclass
      AND tgname='builtin_readers' AND tgenabled='O') OR
    to_regclass('recap_outbox') IS NULL OR to_regclass('recap_due') IS NULL OR
    NOT EXISTS (SELECT FROM pg_trigger WHERE tgrelid='events'::regclass
      AND tgname='event_deadline_fixed' AND tgenabled='O') OR
    (SELECT count(*) FROM pg_trigger WHERE tgfoid='signal_table_change()'::regprocedure
       AND tgenabled='O') <> 6 OR
    NOT EXISTS (SELECT FROM pg_indexes WHERE tablename='fortune_proposals' AND indexname='proposals_by_builtin') OR
    NOT EXISTS (SELECT FROM pg_indexes WHERE tablename='events' AND indexname='events_one_primary') OR
    EXISTS (SELECT FROM draws d JOIN users u ON u.id=d.user_id LEFT JOIN personal_fortunes p ON p.draw_id=d.id
      WHERE d.hidden_at IS NULL AND u.disabled_at IS NULL AND (p.draw_id IS NULL OR p.recipient_id<>d.user_id
         OR p.event_id<>d.event_id OR p.fortune_id IS DISTINCT FROM d.fortune_id)) OR
    EXISTS (SELECT FROM archived_occasions a WHERE NOT EXISTS (
      SELECT FROM personal_fortunes p WHERE p.archive_id=a.id)) OR
    EXISTS (SELECT FROM personal_fortunes p JOIN users u ON u.id=p.recipient_id WHERE u.disabled_at IS NOT NULL) OR
    EXISTS (SELECT FROM users WHERE avatar_id IS NULL OR avatar_id NOT BETWEEN 1 AND 20) OR
    EXISTS (SELECT FROM draws GROUP BY event_id,fortune_id HAVING count(*)>1) THEN
    RAISE EXCEPTION 'Invalid restore';
 END IF;
END $$;
SQL
INNER
