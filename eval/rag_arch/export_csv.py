"""Flatten eval/scores/rag-arch-*.json into CSVs for the report dashboard.

    python3 eval/rag_arch/export_csv.py eval/scores/rag-arch-2026-11-09.json reports/rag-arch
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
d = json.loads(src.read_text())
# optional repeat run (same questions; generation re-run for the closest architectures)
r2 = json.loads(Path(sys.argv[3]).read_text())["generation"] if len(sys.argv) > 3 else {}


def avg(*xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None

RET = {
    "bm25": ("BM25 keyword only", "Naive"),
    "dense": ("Dense embeddings only", "Naive"),
    "hybrid": ("Hybrid BM25 + dense (RRF)", "Naive"),
    "hybrid_route": ("Hybrid + reference routing & filters", "Advanced"),
    "multiquery": ("Hybrid + LLM query rewriting (production retriever)", "Advanced"),
    "hyde": ("HyDE (hypothetical verses) + hybrid", "Advanced"),
    "rerank": ("Rewriting + LLM rerank of top 30", "Advanced"),
    "longctx_select": ("Long context: LLM reads all 700 verses", "No retriever"),
}
GEN = {
    "naive_rag": ("Naive RAG", "Hybrid top 5 → 1 generation call"),
    "advanced_rag": ("Advanced RAG", "Rewrite + rerank top 8 + neighbours → 1 call"),
    "crag": ("Corrective RAG", "Rewrite → grader drops/adds via follow-up search → 1 call"),
    "long_context": ("Long-context (no retrieval)", "All 700 verses in a cached prompt → 1 call"),
    "longctx_rag": ("Long-context select → RAG", "LLM reads all 700 verses, picks 8 → 1 answer call"),
    "agentic": ("Agentic RAG (current)", "Agent with search tools, up to 8 rounds"),
}
TYPES = ["direct_lookup", "topic", "life_situation", "speaker_chapter", "not_addressed"]


def w(name, rows):
    with open(out / name, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)


rows = []
for k, (label, family) in RET.items():
    v = d["retrieval"].get(k)
    if not v:
        continue
    o = v["overall"]
    r = {"id": k, "label": label, "family": family, "hit5": o["hit@5"], "hit10": o["hit@10"],
         "recall10": o["recall@10"], "cost_mean": v["cost_usd"]["mean"], "seconds_mean": v["seconds"]["mean"]}
    for t in TYPES[:-1]:
        r[f"recall10_{t}"] = v["by_type"].get(t, {}).get("recall@10")
    rows.append(r)
w("retrievers.csv", rows)

rows, cells = [], []
for k, (label, how) in GEN.items():
    v = d["generation"].get(k)
    if not v:
        continue
    o, rb = v["overall"], v["overall"]["run_b"]
    v2 = r2.get(k)
    s2 = v2["strict"] if v2 else {}
    rows.append({"id": k, "label": label, "how": how, "runs": 2 if v2 else 1,
                 "card_recall_mean": avg(v["strict"]["card_recall"], s2.get("card_recall")),
                 "card_precision_mean": avg(v["strict"]["card_precision"], s2.get("card_precision")),
                 "card_recall_r2": s2.get("card_recall"), "card_precision_r2": s2.get("card_precision"),
                 "cost_mean_both": avg(v["cost_usd"]["mean"], v2["cost_usd"]["mean"] if v2 else None),
                 "cost_mean_r2": v2["cost_usd"]["mean"] if v2 else None,
                 "recall_r2": v2["overall"]["run_b"]["must_have_recall"] if v2 else None,
                 "precision_r2": v2["overall"]["run_b"]["citation_precision"] if v2 else None,
                 "grounding_flags_r2": v2["overall"]["grounding_failures"] if v2 else None,
                 "recall": rb["must_have_recall"],
                 "precision": rb["citation_precision"], "not_addressed": rb["not_addressed_correct_count"],
                 "card_recall": v["strict"]["card_recall"], "card_precision": v["strict"]["card_precision"],
                 "grounding_failures": o["grounding_failures"], "grounding_real": 0,
                 "failed_questions": v["strict"]["failed_b"],
                 "cost_mean": v["cost_usd"]["mean"], "cost_median": v["cost_usd"]["median"],
                 "seconds_mean": v["seconds"]["mean"], "seconds_p90": v["seconds"]["p90"],
                 "validator_retries": v["validator_retries"], "errors": v["errors"]})
    for t in TYPES:
        if t not in v["by_type"]:
            continue
        bt = v["by_type"][t]["run_b"]
        cells.append({"arch": k, "label": label, "type": t,
                      "value": bt["not_addressed_correct"] if t == "not_addressed" else bt["must_have_recall"],
                      "metric": "not_addressed pass rate" if t == "not_addressed" else "must_have recall",
                      "card_recall": v["strict_by_type"][t]["card_recall"],
                      "card_recall_mean": avg(v["strict_by_type"][t]["card_recall"],
                                              r2[k]["strict_by_type"][t]["card_recall"] if k in r2 else None),
                      "value_mean": avg(bt["not_addressed_correct"] if t == "not_addressed" else bt["must_have_recall"],
                                        (r2[k]["by_type"][t]["run_b"]["not_addressed_correct" if t == "not_addressed" else "must_have_recall"]) if k in r2 else None),
                      "precision": bt.get("citation_precision")})
w("generators.csv", rows)
w("generators_by_type.csv", cells)

qrows = []
for k, (label, _) in GEN.items():
    v = d["generation"].get(k)
    if not v:
        continue
    q2s = {q["id"]: q for q in r2[k]["questions"]} if k in r2 else {}
    for q in v["questions"]:
        q2 = q2s.get(q["id"])
        qrows.append({"card_recall_r2": q2["card_recall"] if q2 else None,
                      "missing_cards_r2": " ".join(q2["missing_cards"]) if q2 else None,"arch": k, "label": label, "qid": q["id"], "type": q["type"],
                      "recall": q["must_have_recall"], "precision": q["citation_precision"],
                      "card_recall": q["card_recall"], "failed": q["failed_b"], "missing_cards": " ".join(q["missing_cards"]),
                      "missing": " ".join(q["missing_must_have"] or []),
                      "off_key": " ".join(q.get("off_key") or []),
                      "na_ok": q["not_addressed_ok"], "cost": q["cost_usd"], "seconds": q["seconds"]})
w("generator_questions.csv", qrows)

prows = [{k: p[k] for k in ("label", "date", "recall", "precision", "life_situation_recall", "not_addressed",
                            "grounding_failures", "cost_mean", "seconds_mean", "file")} for p in d["prior_runs"]]
for i, g in enumerate([d["generation"].get("agentic"), r2.get("agentic")], start=1):
    if g:
        o = g["overall"]
        prows.append({"label": f"Today · agentic run {i} (this benchmark)", "date": "2026-11-09",
                      "recall": o["run_b"]["must_have_recall"], "precision": o["run_b"]["citation_precision"],
                      "life_situation_recall": g["by_type"]["life_situation"]["run_b"]["must_have_recall"],
                      "not_addressed": o["run_b"]["not_addressed_correct_count"],
                      "grounding_failures": o["grounding_failures"], "cost_mean": g["cost_usd"]["mean"],
                      "seconds_mean": g["seconds"]["mean"],
                      "file": "eval/scores/rag-arch-2026-11-09.json" if i == 1 else "eval/scores/rag-arch-2026-11-09-rep2.json"})
w("prior_runs.csv", prows)
w("prior_retrieval.csv", [{"label": k, "hit5": v["hit@5"], "hit10": v["hit@10"], "recall10": v["recall@10"]}
                          for k, v in d["prior_retrieval"].items()])
print("wrote", sorted(p.name for p in out.glob("*.csv")))
