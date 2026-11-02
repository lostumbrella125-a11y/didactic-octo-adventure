#!/usr/bin/env python3
"""Per-answer token use and cost by model for the model-compare runs.

    python3 reports/model-compare/analyze.py --cfg A --run eval/results/model-compare-2026-11-02/run-A-en.json \
        --calls reports/model-compare/calls/A.jsonl --out reports/model-compare/summary-A-en.json

Every `claude` call the server made went through bin/claude, which logged the CLI's per-model usage
(modelUsage). Calls are matched to questions by the question text in the prompt (agent and direct
calls) and by the agent's usage-log path (query rewrites run inside the agent's MCP server).

Cost = tokens x Anthropic API list prices from src/pipeline/usage.py (cache reads at the model's
read rate). Cache writes are priced two ways:
  api_5m  - 1.25 x input, the 5-minute TTL the production SDK backend uses (headline number)
  cli_1h  - 2 x input, the 1-hour TTL the Claude Code CLI actually wrote in these runs
The CLI's own total_cost_usd is reported for reference only.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from pipeline.usage import PRICES  # noqa: E402

FIELDS = ("input", "output", "cache_read", "cache_creation")
MU = {"input": "inputTokens", "output": "outputTokens", "cache_read": "cacheReadInputTokens",
      "cache_creation": "cacheCreationInputTokens"}


def cost(model: str, t: dict, write_factor: float) -> float:
    inp, out, read = PRICES[model]
    return (t["input"] * inp + t["output"] * out + t["cache_read"] * read
            + t["cache_creation"] * inp * write_factor) / 1e6


def load_calls(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", required=True)
    ap.add_argument("--run", required=True, action="append", help="results file (repeat for several)")
    ap.add_argument("--calls", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    qs = []
    for path in a.run:
        run = json.loads(Path(path).read_text())
        for q in run["questions"]:
            if len(a.run) > 1:  # several languages: ids repeat, so prefix the language
                q = {**q, "id": f"{q.get('eval_language') or q.get('language')}:{q['id']}"}
            qs.append(q)
    calls = load_calls(Path(a.calls))
    # longest question text first, so a question that contains another one wins
    by_text = sorted(qs, key=lambda q: -len(q["question"]))

    def owner(prompt: str) -> str | None:
        for q in by_text:
            if q["question"].strip() in (prompt or ""):
                return q["id"]
        return None

    log_owner = {}
    for c in calls:
        if c["kind"] != "rewrite":
            qid = owner(c["prompt"])
            c["qid"] = qid
            if c.get("usage_log") and qid:
                log_owner[c["usage_log"]] = qid
    for c in calls:
        if c["kind"] == "rewrite":
            c["qid"] = log_owner.get(c.get("usage_log"))

    ids = {q["id"] for q in qs}
    per_q: dict[str, dict] = {q["id"]: {"calls": defaultdict(int), "models": defaultdict(lambda: dict.fromkeys(FIELDS, 0)),
                                        "by_kind": defaultdict(lambda: dict.fromkeys(FIELDS, 0)),
                                        "api_5m": 0.0, "cli_1h": 0.0, "cli_reported": 0.0} for q in qs}
    unmatched = []
    for c in calls:
        qid = c.get("qid")
        if qid not in ids:
            unmatched.append({"kind": c["kind"], "prompt": (c["prompt"] or "")[-120:]})
            continue
        p = per_q[qid]
        kind = "agent" if c["kind"].startswith("agent") else c["kind"]
        p["calls"][kind] += 1
        r = c["result"] or {}
        p["cli_reported"] += float(r.get("total_cost_usd") or 0)
        for model, mu in (r.get("modelUsage") or {}).items():
            t = {k: int(mu.get(v) or 0) for k, v in MU.items()}
            for k in FIELDS:
                p["models"][model][k] += t[k]
                p["by_kind"][kind][k] += t[k]
            p["api_5m"] += cost(model, t, 1.25)
            p["cli_1h"] += cost(model, t, 2.0)

    def stats(vals: list[float]) -> dict:
        return {"mean": round(statistics.mean(vals), 5), "median": round(statistics.median(vals), 5),
                "max": round(max(vals), 5), "total": round(sum(vals), 4)}

    totals_model: dict[str, dict] = defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    totals_kind: dict[str, dict] = defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    kind_cost: dict[str, float] = defaultdict(float)
    n_calls: dict[str, int] = defaultdict(int)
    for p in per_q.values():
        for m, t in p["models"].items():
            for k in FIELDS:
                totals_model[m][k] += t[k]
        for kd, t in p["by_kind"].items():
            for k in FIELDS:
                totals_kind[kd][k] += t[k]
        for kd, n in p["calls"].items():
            n_calls[kd] += n
    # cost per kind (call kind -> its model's prices)
    for c in calls:
        if c.get("qid") not in ids:
            continue
        kind = "agent" if c["kind"].startswith("agent") else c["kind"]
        for model, mu in ((c["result"] or {}).get("modelUsage") or {}).items():
            kind_cost[kind] += cost(model, {k: int(mu.get(v) or 0) for k, v in MU.items()}, 1.25)
    models_seen = defaultdict(set)
    for c in calls:
        kind = "agent" if c["kind"].startswith("agent") else c["kind"]
        models_seen[kind] |= set(((c["result"] or {}).get("modelUsage") or {}).keys())

    rb = [q["run_b"] for q in qs]
    out = {
        "config": a.cfg, "run": a.run, "calls_log": a.calls, "n": len(qs),
        "errors": sum(1 for b in rb if b.get("error")),
        "direct_lookups": sum(1 for b in rb if (b.get("metrics") or {}).get("direct_lookup")),
        "attempts_gt1": sum(1 for b in rb if ((b.get("metrics") or {}).get("attempts") or 1) > 1),
        "redacted": sum(1 for b in rb if (b.get("metrics") or {}).get("redacted")),
        "forced_final": sum(1 for b in rb if (b.get("metrics") or {}).get("forced_final_answer")),
        "tool_calls_mean": round(statistics.mean((b.get("metrics") or {}).get("tool_calls") or 0 for b in rb), 2),
        "calls": dict(n_calls),
        "models_seen_by_kind": {k: sorted(v) for k, v in models_seen.items()},
        "cost_api_5m": stats([p["api_5m"] for p in per_q.values()]),
        "cost_cli_1h_writes": stats([p["cli_1h"] for p in per_q.values()]),
        "cost_cli_reported": stats([p["cli_reported"] for p in per_q.values()]),
        "cost_api_5m_by_kind_total": {k: round(v, 4) for k, v in kind_cost.items()},
        "tokens_by_model_total": dict(totals_model),
        "tokens_by_kind_total": dict(totals_kind),
        "tokens_mean_per_answer": {k: round(sum(t[k] for t in totals_model.values()) / len(qs)) for k in FIELDS},
        "unmatched_calls": unmatched,
        "per_question": {qid: {"api_5m": round(p["api_5m"], 5), "cli_1h": round(p["cli_1h"], 5),
                               "calls": dict(p["calls"]), "models": {m: dict(t) for m, t in p["models"].items()}}
                         for qid, p in per_q.items()},
    }
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k not in ("per_question",)}, indent=1))


if __name__ == "__main__":
    main()
