#!/usr/bin/env bash
# Start the server on the CLI backend for one config. Usage: serve.sh <config> <port>
#   A: current setup (every call on GITA_AGENT_MODEL's default, claude-opus-5-5)
#   B: claude-haiku-5-5 for every call
#   C: claude-haiku-5-5 for query rewriting + the direct-lookup shortcut, claude-opus-5-5 agent
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CFG=$1 PORT=$2
HERE="$ROOT/reports/model-compare"
export GITA_REAL_CLAUDE="$(command -v claude)"
export PATH="$HERE/bin:$PATH"            # the MCP server's CLIRewriter finds the wrapper too
export GITA_CLAUDE_BIN="$HERE/bin/claude"
export GITA_CALL_LOG="$HERE/calls/${GITA_CALL_LOG_NAME:-$CFG}.jsonl"
export GITA_AGENT_BACKEND=cli GITA_REWRITER=cli
export PIPELINE_TIMEOUT_S=600 RATE_LIMIT_PER_DAY=100000
export USERS_DB_PATH="$ROOT/var/mc-users-${GITA_CALL_LOG_NAME:-$CFG}.sqlite"
export JWT_SECRET="model-compare-local-only-$(printf '%032d' 0)"
unset GITA_AGENT_MODEL GITA_DIRECT_MODEL GITA_REWRITE_MODEL
case $CFG in
  A) ;;
  B) export GITA_AGENT_MODEL=claude-haiku-5-5 GITA_DIRECT_MODEL=claude-haiku-5-5 GITA_REWRITE_MODEL=claude-haiku-5-5 ;;
  C) export GITA_DIRECT_MODEL=claude-haiku-5-5 GITA_REWRITE_MODEL=claude-haiku-5-5 ;;
  *) echo "config A|B|C" >&2; exit 2 ;;
esac
mkdir -p "$HERE/calls" "$ROOT/var"
cd "$ROOT"
export PYTHONPATH="$ROOT/src:$ROOT/server"
exec python3 -m uvicorn gita_server.app:app --host 127.0.0.1 --port "$PORT"
