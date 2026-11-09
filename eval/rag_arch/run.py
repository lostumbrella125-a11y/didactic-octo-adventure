"""Run every retriever and generator in arch.py on the 50 benchmark questions.

    PYTHONPATH=src:eval/rag_arch python3 eval/rag_arch/run.py OUTDIR [--workers 6] [--only a,b] [ids...]

One record per question in OUTDIR/records/<id>.json (resumable: existing (question, architecture)
results are kept). Agentic transcripts go to OUTDIR/agentic/<id>/.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import arch
from agent.claude_cli import ClaudeCLIAgent
from agent.runner import answer

ap = argparse.ArgumentParser()
ap.add_argument("outdir")
ap.add_argument("ids", nargs="*")
ap.add_argument("--workers", type=int, default=6)
ap.add_argument("--only", default="", help="comma-separated architectures to (re)run")
args = ap.parse_args()

OUT = Path(args.outdir).resolve()
(OUT / "records").mkdir(parents=True, exist_ok=True)
QS = json.loads((arch.ROOT / "eval" / "questions.json").read_text())
if args.ids:
    QS = [q for q in QS if q["id"] in args.ids]
ONLY = set(filter(None, args.only.split(",")))
lock = threading.Lock()


def want(name: str, rec: dict, section: str) -> bool:
    if ONLY and name not in ONLY:
        return False
    prev = rec.get(section, {}).get(name)
    return prev is None or bool(prev.get("error"))


def one(q: dict) -> None:
    path = OUT / "records" / f"{q['id']}.json"
    rec = json.loads(path.read_text()) if path.exists() else {"id": q["id"], "question": q["question"],
                                                               "type": q["type"]}
    rec.setdefault("retrieval", {})
    rec.setdefault("generation", {})
    text = q["question"]

    # The rewrite is shared by multiquery, rerank and crag (cached); its cost is added to each.
    order = ["multiquery"] + [k for k in arch.RETRIEVERS if k != "multiquery"]
    for name in order:
        if not want(name, rec, "retrieval") and not (name == "multiquery" and "rewrite_cost" not in rec):
            continue
        m = arch.Meter()
        t0 = time.time()
        try:
            top = arch.RETRIEVERS[name](text, m)
            res = {"top10": top, "error": None}
        except Exception as e:  # noqa: BLE001
            res = {"top10": [], "error": f"{type(e).__name__}: {e}"}
        res.update(m.as_dict(), seconds=round(time.time() - t0, 2))
        if name == "multiquery":
            rec["rewrite_cost"] = res["cost_usd"]
            rec["rewrite_seconds"] = res["seconds"]
        elif name == "rerank":
            res["cost_usd"] = round(res["cost_usd"] + rec.get("rewrite_cost", 0), 6)
            res["seconds"] = round(res["seconds"] + rec.get("rewrite_seconds", 0), 2)
        rec["retrieval"][name] = res
    retrieved = {k: v["top10"] for k, v in rec["retrieval"].items() if not v.get("error")}
    # rerank needs a 30-deep candidate list; only its top 10 is stored, so advanced_rag re-ranks if needed
    path.write_text(json.dumps(rec, ensure_ascii=False, indent=1))

    for name in arch.GENERATORS:
        if not want(name, rec, "generation"):
            continue
        t0 = time.time()
        try:
            if name == "agentic":
                agent = ClaudeCLIAgent(transcript_dir=OUT / "agentic" / q["id"],
                                       env={"GITA_ISSUES_PATH": str(OUT / "issues.jsonl")})
                r = answer(text, agent=agent, retries=1)
                trace = {"tool_calls": [c for a in r.attempt_stats for c in (a.get("tool_calls") or [])]}
                retrieval_cost = 0.0
            else:
                m = arch.Meter()
                system, evidence, trace = arch.g_evidence(name, text, m, retrieved)
                retrieval_cost = m.cost_usd + (rec.get("rewrite_cost", 0) if name in ("crag", "advanced_rag") else 0)
                if name == "advanced_rag":
                    retrieval_cost = rec["retrieval"]["rerank"]["cost_usd"]
                elif name == "longctx_rag":
                    retrieval_cost = rec["retrieval"]["longctx_select"]["cost_usd"]
                elif name == "naive_rag":
                    retrieval_cost = 0.0
                r = answer(text, agent=arch.Generator(system, evidence, arch.Meter()), retries=1)
            met = r.metrics
            res = {"answer": r.attempts[-1] if not r.redacted else r.final, "final": r.final,
                   "attempts": r.attempts, "cited_ids": r.cited, "redacted": r.redacted,
                   "issues": [[i.__dict__ for i in a] for a in r.issues], "metrics": met,
                   "cost_usd": round(met["cost_usd"] + retrieval_cost, 6),
                   "seconds": round(time.time() - t0, 2), "trace": trace, "error": None}
        except Exception as e:  # noqa: BLE001
            res = {"error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-1500:],
                   "seconds": round(time.time() - t0, 2)}
        rec["generation"][name] = res
        path.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        with lock:
            print(q["id"], name, res.get("error") or f"${res['cost_usd']:.4f} {res['seconds']}s "
                  f"cited={res['cited_ids'][:6]}", flush=True)


with ThreadPoolExecutor(args.workers) as ex:
    for f in [ex.submit(one, q) for q in QS]:
        f.result()
print("done")
