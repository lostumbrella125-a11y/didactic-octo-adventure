#!/usr/bin/env bash
# Restore the users DB from a backup in the "backups" volume.
#
#   deploy/restore.sh --list            list backups (newest first)
#   deploy/restore.sh latest            restore the newest backup
#   deploy/restore.sh users-20261101-033000.sqlite
#
# What it does: stops the backend, checks the backup (PRAGMA integrity_check), saves the current
# DB as pre-restore-<time>.sqlite in the backups volume, replaces the DB, starts the backend and
# waits until it is healthy. Users get 502s/held requests for those few seconds.
#
# Run from anywhere; it uses the docker-compose.yml next to deploy/. COMPOSE overrides the
# compose command (the test harness passes its own project and files), e.g.
#   COMPOSE="docker compose -p myproj -f docker-compose.yml" deploy/restore.sh latest
set -euo pipefail

cd "$(dirname "$0")/.."
read -r -a DC <<< "${COMPOSE:-docker compose}"

case "${1:-}" in
  ""|-h|--help)
    sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
    exit 0 ;;
  --list)
    exec "${DC[@]}" run --rm --no-deps -T backup python /app/deploy/backup.py --list ;;
esac
name="$1"

echo "==> Stopping the backend"
"${DC[@]}" stop backend

echo "==> Restoring ${name}"
if ! "${DC[@]}" run --rm --no-deps -T backup python /app/deploy/backup.py --restore "$name"; then
  echo "!! Restore failed; starting the backend again with the DB unchanged" >&2
  "${DC[@]}" up -d --no-deps backend
  exit 1
fi

echo "==> Starting the backend and waiting until it is healthy"
"${DC[@]}" up -d --no-deps --wait --wait-timeout 180 backend
echo "==> Done. Check: curl -fsS https://\$DOMAIN/health"
