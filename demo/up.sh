#!/usr/bin/env bash
# Start the promo demo on http://127.0.0.1:8020 and seed it once
# (app/scripts/seed_demo.py). The demo login is in that file.
#   bash demo/up.sh           # start; seed only if the database is empty
#   bash demo/up.sh --fresh   # throw the demo data away and seed again
set -euo pipefail
cd "$(dirname "$0")"
if [ "${1:-}" = "--fresh" ]; then docker compose down --volumes --remove-orphans; fi
docker compose up --build -d
for _ in $(seq 90); do
  curl -sf --noproxy '*' --max-time 3 http://127.0.0.1:8020/manifest.webmanifest >/dev/null && break
  sleep 1
done
users=$(docker compose exec -T db psql -U demo -d actpact_demo -tAc 'SELECT count(*) FROM "Users"')
if [ "$users" = "0" ]; then docker compose exec -T app python -m app.scripts.seed_demo; fi
echo "actpact demo: http://127.0.0.1:8020"
