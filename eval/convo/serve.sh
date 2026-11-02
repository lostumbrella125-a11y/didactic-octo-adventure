#!/usr/bin/env bash
# Start the real server (same app as production: auth, conversations, 10-turn memory, SSE) on the
# Claude Code CLI backend, for the conversation benchmark. No API key needed.
#   Usage: eval/convo/serve.sh <port> <state-dir>
# Every `claude` call the server makes (agent, final answer, query rewrite, direct lookup) goes
# through eval/convo/bin/claude, which logs the CLI's per-model token usage to <state-dir>/calls.jsonl.
# Model settings (GITA_AGENT_MODEL, GITA_REWRITE_MODEL, GITA_DIRECT_MODEL, HISTORY_TURNS, ...) are
# passed through from the caller's environment, so an architecture change is benchmarked by
# exporting its settings (or checking out its code) before running eval/convo/run.py.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PORT=$1 STATE=$2
HERE="$ROOT/eval/convo"
mkdir -p "$STATE"
export GITA_REAL_CLAUDE="${GITA_REAL_CLAUDE:-$(command -v claude)}"
export PATH="$HERE/bin:$PATH"            # the MCP server's query rewriter finds the wrapper too
export GITA_CLAUDE_BIN="$HERE/bin/claude"
export GITA_CALL_LOG="$STATE/calls.jsonl"
export GITA_AGENT_BACKEND=cli GITA_REWRITER=cli
export PIPELINE_TIMEOUT_S="${PIPELINE_TIMEOUT_S:-600}" RATE_LIMIT_PER_DAY=100000
export USERS_DB_PATH="$STATE/users.sqlite"
export JWT_SECRET="convo-benchmark-local-only-$(printf '%032d' 0)"
export LOG_LEVEL="${LOG_LEVEL:-WARNING}"
cd "$ROOT"
export PYTHONPATH="$ROOT/src:$ROOT/server"
exec python3 -m uvicorn gita_server.app:app --host 127.0.0.1 --port "$PORT" --log-level warning
