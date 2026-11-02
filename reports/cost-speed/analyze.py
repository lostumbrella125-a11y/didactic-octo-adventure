#!/usr/bin/env python3
"""Cost and speed profile per answer, from a CLI-backend eval run and its per-call logs.

    python3 reports/cost-speed/analyze.py \
        --run eval/results/cost-speed-2026-11-02/run-A1.json \
        --calls reports/cost-speed/calls/A1.jsonl --out reports/cost-speed/profile-A1.json

Every `claude` call the server made went through bin/claude, which logged the CLI's usage and kept
the call's stdout (stream-json for agent calls). From the transcripts this script gets, per agent
call: each model round (one API request), its input-side tokens, the tool calls it made, the size
of each tool result, and the output tokens of the final answer turn.

Cost = tokens x Anthropic API list prices (src/pipeline/usage.py), cache writes at 1.25 x input
(the 5-minute TTL the production SDK backend uses). The CLI's own reported cost is not used.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from pipeline.usage import PRICES  # noqa: E402

WRITE = 1.25
F = ("input", "output", "cache_read", "cache_creation")
MU = {"input": "inputTokens", "output": "outputTokens", "cache_read": "cacheReadInputTokens",
      "cache_creation": "cacheCreationInputTokens"}
U = {"input": "input_tokens", "output": "output_tokens", "cache_read": "cache_read_input_tokens",
     "cache_creation": "cache_creation_input_tokens"}


def price_parts(model: str, t: dict) -> dict:
    inp, out, read = PRICES[model]
    return {"input": t["input"] * inp / 1e6, "output": t["output"] * out / 1e6,
            "cache_read": t["cache_read"] * read / 1e6, "cache_creation": t["cache_creation"] * inp * WRITE / 1e6}


def parse_transcript(path: Path) -> dict:
    """Rounds of one agent call: [{id, usage, tool_uses:[{id,name,input}], text}] + tool result sizes."""
    msgs: dict[str, dict] = {}
    order: list[str] = []
    results: dict[str, int] = {}
    result = None
    for line in path.read_text().splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        t = d.get("type")
        if t == "assistant":
            m = d.get("message") or {}
            mid = m.get("id") or f"m{len(order)}"
            if mid not in msgs:
                msgs[mid] = {"id": mid, "usage": {k: int((m.get("usage") or {}).get(v) or 0) for k, v in U.items()},
                             "tool_uses": [], "text": ""}
                order.append(mid)
            r = msgs[mid]
            r["usage"]["output"] = max(r["usage"]["output"], int((m.get("usage") or {}).get("output_tokens") or 0))
            for c in m.get("content") or []:
                if c.get("type") == "tool_use":
                    r["tool_uses"].append({"id": c.get("id"), "name": str(c.get("name", "")).removeprefix("mcp__gita__"),
                                           "input": c.get("input") or {}})
                elif c.get("type") == "text":
                    r["text"] += c.get("text") or ""
        elif t == "user":
            for c in (d.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    content = c.get("content")
                    if isinstance(content, list):
                        txt = "".join(x.get("text", "") for x in content if isinstance(x, dict))
                    else:
                        txt = str(content or "")
                    results[c.get("tool_use_id")] = len(txt)
        elif t == "result":
            result = d
    rounds = [msgs[i] for i in order]
    total_out = int(((result or {}).get("usage") or {}).get("output_tokens") or 0)
    # streamed snapshots undercount the output of the last (text) message: give it the remainder
    if rounds:
        known = sum(r["usage"]["output"] for r in rounds[:-1])
        rounds[-1]["usage"]["output"] = max(rounds[-1]["usage"]["output"], total_out - known)
    for r in rounds:
        for u in r["tool_uses"]:
            u["result_chars"] = results.get(u["id"], 0)
    return {"rounds": rounds}


def words(s: str) -> int:
    return len(re.findall(r"\S+", s or ""))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--calls", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    run = json.loads(Path(a.run).read_text())
    qs = run["questions"]
    calls = [json.loads(x) for x in Path(a.calls).read_text().splitlines() if x.strip()]
    by_text = sorted(qs, key=lambda q: -len(q["question"]))

    def owner(prompt: str) -> str | None:
        for q in by_text:
            if q["question"].strip() in (prompt or ""):
                return q["id"]
        return None

    log_owner = {}
    for c in sorted(calls, key=lambda c: c["t"]):
        if c["kind"] != "rewrite":
            c["qid"] = owner(c["prompt"])
            if c.get("usage_log") and c["qid"]:
                log_owner[c["usage_log"]] = c["qid"]
    for c in calls:
        if c["kind"] == "rewrite":
            c["qid"] = log_owner.get(c.get("usage_log"))
    ids = {q["id"] for q in qs}
    unmatched = [c["kind"] for c in calls if c.get("qid") not in ids]

    per: dict[str, dict] = {}
    for q in qs:
        b = q["run_b"]
        m = b.get("metrics") or {}
        ans = b.get("answer") or ""
        head = re.split(r"\*\*[^*\n]+:\*\*", ans)
        per[q["id"]] = {
            "id": q["id"], "type": q["id"].split("-")[0], "question": q["question"],
            "direct": bool(m.get("direct_lookup")), "attempts": int(m.get("attempts") or 1),
            "tool_calls_metric": int(m.get("tool_calls") or 0), "tool_rounds_metric": int(m.get("tool_rounds") or 0),
            "answer_chars": len(ans), "answer_words": words(ans),
            "interp_words": words(head[-1]) if len(head) >= 3 else None,
            "cited": len(set(re.findall(r"\{\{(?:verse|quote):([\d.]+)", ans))),
            "server_seconds": m.get("server_seconds"),
            "calls": Counter(), "tokens": dict.fromkeys(F, 0), "cost": dict.fromkeys(F, 0.0),
            "cost_by_kind": defaultdict(float), "tokens_by_kind": defaultdict(lambda: dict.fromkeys(F, 0)),
            "model_rounds": 0, "tool_rounds": 0, "tools": Counter(), "tool_result_chars": Counter(),
            "final_output": 0, "final_text_chars": 0, "toolturn_output": 0, "rewrite_seconds": 0.0,
            "rounds": [], "cli_seconds": 0.0,
        }

    for c in sorted(calls, key=lambda c: c["t"]):
        p = per.get(c.get("qid"))
        if p is None:
            continue
        kind = c["kind"]
        if kind == "agent":
            # the first agent call of a question is the answer; later ones are validator retries
            kind = "agent" if p["calls"]["agent"] == 0 else "agent_retry"
            p["_last_agent"] = kind
        elif kind == "agent_final":  # forced final turn: belongs to the agent call it resumes
            kind = p.get("_last_agent", "agent")
        if c["kind"] == "direct" and p["calls"]["direct"] > 0:
            kind = "direct_retry"
        p["calls"][kind] += 1
        p["cli_seconds"] += c["seconds"]
        if kind == "rewrite":
            p["rewrite_seconds"] += c["seconds"]
        for model, mu in ((c.get("result") or {}).get("modelUsage") or {}).items():
            t = {k: int(mu.get(v) or 0) for k, v in MU.items()}
            pp = price_parts(model, t)
            for k in F:
                p["tokens"][k] += t[k]
                p["cost"][k] += pp[k]
                p["tokens_by_kind"][kind][k] += t[k]
            p["cost_by_kind"][kind] += sum(pp.values())
        tp = c.get("transcript")
        if c["kind"].startswith("agent") and tp and Path(tp).exists():
            tr = parse_transcript(Path(tp))
            for i, r in enumerate(tr["rounds"]):
                is_tool = bool(r["tool_uses"])
                p["model_rounds"] += 1
                if is_tool:
                    p["tool_rounds"] += 1
                    p["toolturn_output"] += r["usage"]["output"]
                    for u in r["tool_uses"]:
                        p["tools"][u["name"]] += 1
                        p["tool_result_chars"][u["name"]] += u["result_chars"]
                elif kind == "agent":
                    p["final_output"] += r["usage"]["output"]
                    p["final_text_chars"] += len(r["text"])
                p["rounds"].append({"call": kind, "n": i + 1, **r["usage"],
                                    "tools": [{"name": u["name"], "input": u["input"], "result_chars": u["result_chars"]}
                                              for u in r["tool_uses"]]})
        elif c["kind"] == "direct":
            u = (c.get("result") or {}).get("usage") or {}
            if kind == "direct":
                p["final_output"] += int(u.get("output_tokens") or 0)
                txt = Path(c["transcript"]).read_text() if c.get("transcript") else ""
                try:
                    p["final_text_chars"] += len(json.loads(txt).get("result") or "")
                except ValueError:
                    pass
            p["model_rounds"] += 1
            p["rounds"].append({"call": kind, "n": 1, **{k: int(u.get(v) or 0) for k, v in U.items()}, "tools": []})

    rows = []
    for p in per.values():
        p["cost_total"] = sum(p["cost"].values())
        p["retries"] = p["attempts"] - 1
        p["rewrites"] = p["calls"]["rewrite"]
        p["tool_calls"] = sum(p["tools"].values())
        p.pop("_last_agent", None)
        p["calls"] = dict(p["calls"])
        p["tools"] = dict(p["tools"])
        p["tool_result_chars"] = dict(p["tool_result_chars"])
        p["cost_by_kind"] = dict(p["cost_by_kind"])
        p["tokens_by_kind"] = {k: dict(v) for k, v in p["tokens_by_kind"].items()}
        rows.append(p)
    out = {"run": a.run, "calls_log": a.calls, "n": len(rows), "unmatched_calls": unmatched,
           "cost_mean": round(statistics.mean(r["cost_total"] for r in rows), 5), "answers": rows}
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "answers"}, indent=1))


if __name__ == "__main__":
    main()
