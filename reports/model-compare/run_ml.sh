#!/usr/bin/env bash
# Multilingual eval (20 questions x 9 languages) for one config. Usage: run_ml.sh <config> <port>
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
CFG=$1 PORT=$2
OUT=eval/results/model-compare-2026-11-02/ml-$CFG
mkdir -p "$OUT" reports/model-compare/logs
GITA_CALL_LOG_NAME="$CFG-ml" bash reports/model-compare/serve.sh "$CFG" "$PORT" > "reports/model-compare/logs/serve-$CFG-ml.log" 2>&1 &
SRV=$!
for i in $(seq 1 60); do curl -sf "localhost:$PORT/health" >/dev/null && break; sleep 1; done
for c in hi hi-Latn ta te kn ml mr bn gu; do
  python3 eval/api_run.py --base-url "http://localhost:$PORT" --questions "eval/multilingual/questions.$c.json" \
    --out "$OUT/run-$c.json" --workers 4 --users-db "var/mc-users-$CFG-ml.sqlite" --timeout 900 \
    --run-id "model-compare-$CFG-ml-$c"
done
kill $SRV
