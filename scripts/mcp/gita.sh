#!/usr/bin/env bash
# Start the Gita search MCP server (stdio). Run from the repo root (Claude Code does this).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m gita_search.server
