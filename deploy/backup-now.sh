#!/usr/bin/env bash
# Take a backup of the users DB right now (in addition to the daily one), then rotate.
# Optional: copy all backups to a host folder, e.g. before an update or for off-site storage:
#   deploy/backup-now.sh ./backups-copy
set -euo pipefail

cd "$(dirname "$0")/.."
read -r -a DC <<< "${COMPOSE:-docker compose}"

"${DC[@]}" run --rm --no-deps -T backup python /app/deploy/backup.py --once

if [ -n "${1:-}" ]; then
  mkdir -p "$1"
  "${DC[@]}" run --rm --no-deps -T --entrypoint sh backup -c 'tar -C /backups -cf - .' | tar -C "$1" -xf -
  echo "Copied backups to $1"
fi
