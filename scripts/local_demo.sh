#!/bin/sh
# Restore only the private, two-account seed on an empty local Compose cluster.
set -eu
cd "$(dirname "$0")/.."
test -s private/local-accounts.dump || { echo "Missing private/local-accounts.dump" >&2; exit 1; }
docker compose up -d --no-recreate --wait db mailpit
case "${1:-restore}" in
  check) mode=check ;;
  restore) mode=restore ;;
  *) exit 2 ;;
esac
docker compose exec -T db sh -eu -c '
  export PGUSER="$POSTGRES_USER"
  target="$POSTGRES_DB"
  if [ "$1" = check ]; then
    target="fb_seed_$$"
    createdb "$target"
    trap '\''dropdb "$target"'\'' EXIT
  fi
  test "$(psql -XAt -d "$target" -c "select count(*) from pg_stat_user_tables")" = 0 ||
    { echo "Database already populated. No changes made." >&2; exit 1; }
  pg_restore --no-owner --no-acl --single-transaction --exit-on-error -d "$target"
  test "$(psql -XAt -d "$target" -c "select count(*) from users")" = 2
  test "$(psql -XAt -d "$target" -c "select count(*) from groups")" = 0
  test "$(psql -XAt -d "$target" -c "select count(*) from sessions")" = 0
  test "$(psql -XAt -d "$target" -c "select version_num from alembic_version")" = 0023
  test "$(psql -XAt -d "$target" -c "select count(*) from builtin_fortunes where active")" = 10
  echo "Local seed verified."
' sh "$mode" <private/local-accounts.dump
