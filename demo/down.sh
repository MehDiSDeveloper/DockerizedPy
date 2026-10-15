#!/usr/bin/env bash
# Remove the promo demo completely: containers, their image and both data volumes.
set -euo pipefail
cd "$(dirname "$0")"
docker compose down --rmi local --volumes --remove-orphans
echo "actpact demo removed"
