#!/usr/bin/env bash
# Profiling run: current config (all Opus 5.5, CLI backend), 50 English questions, with every
# `claude` call logged and its stdout kept. Usage: run.sh <tag> <port>
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
TAG=$1 PORT=$2
HERE="$ROOT/reports/cost-speed"
OUT=eval/results/cost-speed-2026-11-02
mkdir -p "$OUT" "$HERE/calls" "$HERE/logs" "$ROOT/var"
(
  export GITA_REAL_CLAUDE="$(command -v claude)"
  export PATH="$HERE/bin:$PATH"
  export GITA_CLAUDE_BIN="$HERE/bin/claude"
  export GITA_CALL_LOG="$HERE/calls/$TAG.jsonl"
  export GITA_TRANSCRIPT_DIR="$ROOT/var/cost-speed-transcripts/$TAG"
  export GITA_AGENT_BACKEND=cli GITA_REWRITER=cli
  export PIPELINE_TIMEOUT_S=600 RATE_LIMIT_PER_DAY=100000
  export USERS_DB_PATH="$ROOT/var/cs-users-$TAG.sqlite"
  export JWT_SECRET="cost-speed-local-only-$(printf '%032d' 0)"
  unset GITA_AGENT_MODEL GITA_DIRECT_MODEL GITA_REWRITE_MODEL
  export PYTHONPATH="$ROOT/src:$ROOT/server"
  exec python3 -m uvicorn gita_server.app:app --host 127.0.0.1 --port "$PORT"
) > "$HERE/logs/serve-$TAG.log" 2>&1 &
SRV=$!
for i in $(seq 1 60); do curl -sf "localhost:$PORT/health" >/dev/null && break; sleep 1; done
python3 eval/api_run.py --base-url "http://localhost:$PORT" --questions eval/questions.json \
  --out "$OUT/run-$TAG.json" --workers 3 --users-db "var/cs-users-$TAG.sqlite" --timeout 900 \
  --run-a-from eval/results/run-2026-11-01-r3.json --run-id "cost-speed-$TAG"
kill $SRV
