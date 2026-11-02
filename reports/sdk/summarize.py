#!/usr/bin/env python3
"""CLI vs SDK comparison from the committed eval results + per-call usage logs (reports/sdk/*.jsonl).

    python3 reports/sdk/summarize.py > reports/sdk/summary.json
"""
import glob
import json
import statistics as st
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ML = ["hi", "hi-Latn", "ta", "te", "kn", "ml", "mr", "bn", "gu"]


def answers(files):
    out = []
    for f in files:
        for q in json.load(open(REPO / f))["questions"]:
            m = q["run_b"].get("metrics") or {}
            out.append({"file": f, "id": q["id"], "seconds": q["run_b"]["timing"]["done_s"],
                        "cost": m.get("cost_usd"), "tokens": m.get("tokens") or {}})
    return out


def stats(rows):
    s = [r["seconds"] for r in rows]
    c = [r["cost"] for r in rows if r["cost"] is not None]
    tok = {k: [r["tokens"].get(k, 0) for r in rows] for k in ("input", "output", "cache_read", "cache_creation")}
    return {"n": len(rows), "mean_s": round(st.mean(s), 1), "worst_s": round(max(s), 1),
            "mean_cost": round(st.mean(c), 4), "worst_cost": round(max(c), 4), "total_cost": round(sum(c), 2),
            "mean_tokens": {k: round(st.mean(v)) for k, v in tok.items()},
            "total_tokens": {k: sum(v) for k, v in tok.items()},
            "answers_cache_read_0": [r["id"] for r in rows if r["tokens"].get("cache_read", 0) == 0]}


def calls(path):
    rows = [json.loads(line) for line in open(REPO / path)]
    agent = [r for r in rows if not r["rewrite"]]
    zero = [i + 1 for i, r in enumerate(agent) if r["cache_read"] == 0]
    return {"calls": len(rows), "agent_calls": len(agent), "rewrite_calls": len(rows) - len(agent),
            "agent_calls_cache_read_0_positions": zero,
            "agent_calls_from_2nd_with_cache_read": sum(r["cache_read"] > 0 for r in agent[1:]),
            "first_10_agent_calls": [{k: r[k] for k in ("input", "output", "cache_read", "cache_creation")}
                                     for r in agent[:10]],
            "total": {k: sum(r[k] for r in rows) for k in ("input", "output", "cache_read", "cache_creation")}}


cli_en = "eval/results/run-api-2026-11-01/run-api-en.json"
sdk = "eval/results/run-sdk-2026-11-02"
out = {
    "en": {"cli": stats(answers([cli_en])),
           "sdk_medium_1": stats(answers([f"{sdk}/run-sdk-en.json"])),
           "sdk_medium_2": stats(answers([f"{sdk}/run-sdk-en-medium-2.json"])),
           "sdk_high": stats(answers([f"{sdk}/run-sdk-en-high.json"]))},
    "ml": {"cli": stats(answers([f"eval/results/run-api-2026-11-01/ml/run-{c}.json" for c in ML])),
           "sdk": stats(answers([f"{sdk}/ml/run-{c}.json" for c in ML]))},
    "calls": {Path(p).stem: calls(p) for p in sorted(glob.glob(str(REPO / "reports/sdk/*-calls.jsonl")))},
}
print(json.dumps(out, indent=1))
