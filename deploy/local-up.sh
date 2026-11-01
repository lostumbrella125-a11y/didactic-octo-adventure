#!/usr/bin/env bash
# One-command local start: creates .env from .env.example on first run (with a random
# JWT_SECRET), then builds and starts the whole stack and waits until it is healthy.
#
#   ./deploy/local-up.sh              build (if needed) and start
#   ./deploy/local-up.sh --no-build   start with the images already built
#
# Then: https://localhost/health (Caddy's local CA, see DEPLOY.md), http://localhost/health,
# and http://10.0.2.2 from the Android emulator. Stop: docker compose down
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example (local mode: DOMAIN=localhost, CADDY_MODE=local)."
fi

if ! grep -qE '^JWT_SECRET=.{32,}$' .env; then
  secret="$(openssl rand -hex 32 2>/dev/null || python3 -c 'import secrets; print(secrets.token_hex(32))')"
  if grep -qE '^JWT_SECRET=' .env; then
    sed -i.bak "s/^JWT_SECRET=.*/JWT_SECRET=${secret}/" .env && rm -f .env.bak
  else
    echo "JWT_SECRET=${secret}" >> .env
  fi
  echo "Generated a random JWT_SECRET in .env."
fi

if ! grep -qE '^ANTHROPIC_API_KEY=.+' .env; then
  echo "Note: ANTHROPIC_API_KEY is empty in .env; the app runs but questions return service_unavailable."
fi

build_flag=--build
[ "${1:-}" = "--no-build" ] && build_flag=--no-build
docker compose up -d "$build_flag" --wait --wait-timeout 300
docker compose ps
echo
echo "Stack is up:"
echo "  http://localhost/health        (plain http; Android emulator: http://10.0.2.2)"
echo "  https://localhost/health       (Caddy local CA; curl -k or trust the root cert, see DEPLOY.md)"
echo "Logs: docker compose logs -f    Stop: docker compose down"
