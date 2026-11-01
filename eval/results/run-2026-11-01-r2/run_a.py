"""Run A: hybrid_search(question, limit=10) for every question, rewriting off and on.

    PYTHONPATH=src:eval/results/run-2026-11-01-r2 python3 eval/results/run-2026-11-01-r2/run_a.py OUT.json
"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from gita_search.core import GitaSearch
from cli_rewriter import CLIRewriter

qs = json.load(open("eval/questions.json"))
s = GitaSearch()
rw = CLIRewriter()
# Rewrites are fetched in parallel first (cached), then searches run sequentially.
with ThreadPoolExecutor(8) as ex:
    list(ex.map(lambda q: rw(q["question"]) if s.plan(q["question"], rewrite=False)["route"] == "search" else None, qs))

def pack(res, p):
    res = res[:10]  # reference route returns every named verse; keep the top 10
    return {"top10": [r["verse"]["id"] for r in res], "scores": [r["score"] for r in res],
            "route": p["route"], "filters": {"speaker": p.get("speaker"), "chapter": p.get("chapter")},
            "queries": p.get("queries"),
            "query_ranks": [r.get("query_ranks") for r in res] if any("query_ranks" in r for r in res) else None}

out = []
for q in qs:
    row = {"id": q["id"], "type": q["type"], "question": q["question"]}
    for name, on in (("rewrite_off", False), ("rewrite_on", True)):
        p = s.plan(q["question"], rewrite=on, rewriter=rw)
        res = s.hybrid_search(q["question"], limit=10, rewrite=on, rewriter=rw)
        row[name] = pack(res, p)
    row["rewrite_on"]["rewriter_raw"] = rw.log.get(q["question"], {}).get("raw")
    out.append(row)
json.dump(out, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
print(len(out), "questions;", sum(v.get("cost_usd") or 0 for v in rw.log.values()), "usd rewriting")
for r in out[:3]: print(r["id"], r["rewrite_off"]["route"], r["rewrite_off"]["top10"][:5], r["rewrite_on"]["top10"][:5])
