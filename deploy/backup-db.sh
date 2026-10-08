#!/usr/bin/env bash
# Dumps Postgres to data/backups/db-<UTC timestamp>.dump (pg_dump custom format, compressed).
# Run from anywhere; it works in the app directory (the one with .env and docker-compose.yml).
# Schedule it right before the nightly archive of data/. Keeps the newest $KEEP dumps (default
# 3) here; the nightly archive keeps the history.
#
#   deploy/backup-db.sh            # prints the path of the new dump
#   KEEP=7 deploy/backup-db.sh
set -euo pipefail
cd "$(dirname "$0")/.."

keep="${KEEP:-3}"
mkdir -p data/backups
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
final="data/backups/db-$stamp.dump"
partial="data/backups/.db-$stamp.dump.partial"
trap 'rm -f "$partial"' EXIT

docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --compress=6' > "$partial"
# A dump that pg_restore cannot list is useless; fail loudly instead of keeping it.
docker compose exec -T db pg_restore --list < "$partial" > /dev/null
mv "$partial" "$final"
chmod 600 "$final"

ls -1t data/backups/db-*.dump | tail -n +"$((keep + 1))" | xargs -r rm --
echo "$final"
