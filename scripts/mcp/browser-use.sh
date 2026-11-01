#!/usr/bin/env bash
# browser-use MCP server (stdio), headless, using the browser-use uv tool's Python.
export BROWSER_USE_HEADLESS="${BROWSER_USE_HEADLESS:-true}"
export BROWSER_USE_DISABLE_EXTENSIONS="${BROWSER_USE_DISABLE_EXTENSIONS:-true}"
export ANONYMIZED_TELEMETRY="${ANONYMIZED_TELEMETRY:-false}"
PY="$(ls -d "$HOME"/.local/share/uv/tools/browser-use/bin/python 2>/dev/null)"
[ -x "$PY" ] || { echo "browser-use not installed; run scripts/setup-web-tools.sh" >&2; exit 1; }
exec "$PY" -m browser_use.mcp
