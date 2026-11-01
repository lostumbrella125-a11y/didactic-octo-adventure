#!/usr/bin/env bash
# Crawl4AI MCP server (stdio) using the crawl4ai uv tool's Python.
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HOME/.local/share/uv/tools/crawl4ai/bin/python"
[ -x "$PY" ] || { echo "crawl4ai not installed; run scripts/setup-web-tools.sh" >&2; exit 1; }
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-/opt/pw-browsers}"
exec "$PY" -I "$HERE/crawl4ai_server.py"
