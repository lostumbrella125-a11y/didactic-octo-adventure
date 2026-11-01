"""Run A: hybrid_search(question, limit=10) for every question, with query rewriting ON (the
default; scored) and, for comparison, OFF.

The rewriter is gita_search.rewrite.default_rewriter(): CLIRewriter here (no ANTHROPIC_API_KEY,
authenticated Claude Code CLI). One rewrite per question, shared by plan and search.

    PYTHONPATH=src python3 eval/results/run-2026-11-01-r3/run_a.py OUT.json
"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
from gita_search.core import GitaSearch
from gita_search.rewrite import CLIRewriter, default_rewriter

qs = json.load(open("eval/questions.json"))
s = GitaSearch()
assert s.rewrite_default, "rewriting should be on by default"
rw = default_rewriter()
assert isinstance(rw, CLIRewriter), type(rw)
with ThreadPoolExecutor(8) as ex:  # fetch rewrites in parallel first (cached)
    list(ex.map(lambda q: rw(q["question"]) if s.plan(q["question"], rewrite=False)["route"] == "search" else None, qs))


def pack(res, p):
    res = res[:10]  # reference route returns every named verse; keep the top 10
    return {"top10": [r["verse"]["id"] for r in res], "scores": [r["score"] for r in res],
            "route": p["route"], "filters": {"speaker": p.get("speaker"), "chapter": p.get("chapter")},
            "queries": p.get("queries"), "rewrite_error": p.get("rewrite_error"),
            "query_ranks": [r.get("query_ranks") for r in res] if any("query_ranks" in r for r in res) else None}


out = []
for q in qs:
    row = {"id": q["id"], "type": q["type"], "question": q["question"]}
    for name, on in (("rewrite_on", None), ("rewrite_off", False)):  # None = the default (on)
        p = s.plan(q["question"], rewrite=on, rewriter=rw)
        res = s.hybrid_search(q["question"], limit=10, rewrite=on, rewriter=rw)
        row[name] = pack(res, p)
    out.append(row)
json.dump(out, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
print(len(out), "questions;", round(rw.cost_usd, 4), "usd rewriting")
