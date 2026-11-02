#!/usr/bin/env bash
# English eval for one config: start its server, run the 50 questions, stop the server.
# Usage: run_en.sh <config> <port>
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
CFG=$1 PORT=$2
OUT=eval/results/model-compare-2026-11-02
mkdir -p "$OUT" reports/model-compare/logs
bash reports/model-compare/serve.sh "$CFG" "$PORT" > "reports/model-compare/logs/serve-$CFG.log" 2>&1 &
SRV=$!
for i in $(seq 1 60); do curl -sf "localhost:$PORT/health" >/dev/null && break; sleep 1; done
python3 eval/api_run.py --base-url "http://localhost:$PORT" --questions eval/questions.json \
  --out "$OUT/run-$CFG-en.json" --workers 3 --users-db "var/mc-users-$CFG.sqlite" --timeout 900 \
  --run-a-from eval/results/run-2026-11-01-r3.json --run-id "model-compare-$CFG-en"
kill $SRV
