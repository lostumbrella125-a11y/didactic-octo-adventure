"""Score the RAG-architecture run with eval/score.py and collect the earlier scored runs.

    git show origin/eval-key:eval/answer_key.json > /tmp/answer_key.json   # read only
    PYTHONPATH=src:eval/rag_arch python3 eval/rag_arch/build_scores.py \
        eval/results/rag-arch-2026-11-09 /tmp/answer_key.json eval/scores/rag-arch-2026-11-09.json

Retrievers get score.py's Run A metrics (hit@5, hit@10, recall@10 of must_have) on their top 10.
Generators get the full score.py treatment (citation precision, must_have recall, not_addressed,
grounding) on their pre-render placeholder answer, exactly like the agentic runs.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
import score as S  # noqa: E402

from render import default_store  # noqa: E402
from validator import Validator, redact  # noqa: E402

RUN_DIR, KEY, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
key = {k["id"]: k for k in json.loads(KEY.read_text())}
gita = json.loads((ROOT / "data" / "gita.json").read_text())
recs = sorted((json.loads(p.read_text()) for p in (RUN_DIR / "records").glob("*.json")),
              key=lambda r: [q["id"] for q in json.loads((ROOT / "eval/questions.json").read_text())].index(r["id"]))
TYPES = ["direct_lookup", "topic", "life_situation", "speaker_chapter", "not_addressed"]
validator = Validator(default_store())


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def dist(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    s = sorted(xs)
    return {"mean": round(statistics.mean(s), 4), "median": round(statistics.median(s), 4),
            "p90": round(s[min(len(s) - 1, int(0.9 * len(s)))], 4), "max": round(s[-1], 4),
            "total": round(sum(s), 4)}


# ------------------------------------------------------------------ retrieval
retrieval = {}
names = list(recs[0]["retrieval"])
for name in names:
    rows = []
    for r in recs:
        res = r["retrieval"].get(name) or {"top10": [], "error": "missing"}
        must = key[r["id"]]["must_have"]
        m = S.run_a_metrics(res["top10"], must)
        rows.append({"id": r["id"], "type": r["type"], **m, "top10": res["top10"],
                     "cost_usd": res.get("cost_usd"), "seconds": res.get("seconds"), "error": res.get("error")})
    agg = lambda rs: {k: mean(x[k] for x in rs) for k in ("hit@5", "hit@10", "recall@10")}  # noqa: E731
    retrieval[name] = {"overall": agg(rows),
                       "by_type": {t: agg([x for x in rows if x["type"] == t]) for t in TYPES[:-1]},
                       "cost_usd": dist([x["cost_usd"] for x in rows]),
                       "seconds": dist([x["seconds"] for x in rows]),
                       "errors": sum(bool(x["error"]) for x in rows), "questions": rows}

# ------------------------------------------------------------------ generation
generation = {}
gen_names = [g for g in ["naive_rag", "advanced_rag", "crag", "long_context", "longctx_rag", "agentic"]
             if any(g in r["generation"] for r in recs)]
for name in gen_names:
    qs = []
    for r in recs:
        g = r["generation"].get(name) or {"error": "missing"}
        if g.get("error"):
            ans = ""
        else:
            ans = g["attempts"][-1]
            if g.get("redacted"):
                ans = redact(ans, validator.validate(ans))
        ev = (g.get("trace") or {}).get("evidence_ids") or []
        qs.append({"id": r["id"], "type": r["type"], "question": r["question"],
                   "run_a": {"top10": ev[:10] if name != "long_context" else []},
                   "run_b": {"answer": ans, "cited_ids": g.get("cited_ids", []), "error": g.get("error"),
                             "metrics": {**(g.get("metrics") or {}), "cost_usd": g.get("cost_usd"),
                                         "seconds": g.get("seconds")}}})
    run = {"settings": {"run_a": {"rewrite": True}}, "questions": qs}
    sc = S.score(run, list(key.values()), gita, "placeholders")
    per_q = []
    for q, sq, r in zip(qs, sc["questions"], recs, strict=True):
        g = r["generation"].get(name) or {}
        k = key[q["id"]]
        rel = set(k["must_have"]) | set(k.get("acceptable") or [])
        cards = list(dict.fromkeys(g.get("cited_ids") or []))
        card_recall = (round(sum(m in cards for m in k["must_have"]) / len(k["must_have"]), 4)
                       if k["must_have"] else None)
        card_prec = (round(sum(c in rel for c in cards) / len(cards), 4)
                     if cards and q["type"] != "not_addressed" else None)
        reasons_b = [x for x in (sq.get("failure_reasons") or []) if not x.startswith("Run A")]
        per_q.append({"cards": cards, "missing_cards": [m for m in k["must_have"] if m not in cards], "card_recall": card_recall, "card_precision": card_prec,
                      "failed_b": bool(reasons_b), "failure_reasons_b": reasons_b,"id": q["id"], "type": q["type"], "cited": sq["run_b"].get("cited_ids"), "off_key": sq["run_b"].get("off_key_cited"),
                      "must_have_recall": sq["run_b"].get("must_have_recall"),
                      "citation_precision": sq["run_b"].get("citation_precision"),
                      "missing_must_have": sq["run_b"].get("missing_must_have"),
                      "not_addressed_ok": sq["run_b"].get("not_addressed_correct"),
                      "grounding_failures": (sq.get("grounding") or {}).get("failures"),
                      "failed": sq.get("failed"), "failure_reasons": sq.get("failure_reasons"),
                      "cost_usd": g.get("cost_usd"), "seconds": g.get("seconds"),
                      "attempts": (g.get("metrics") or {}).get("attempts"),
                      "tool_calls": (g.get("metrics") or {}).get("tool_calls"),
                      "error": g.get("error")})
    def strict(rows):
        return {"card_recall": mean(x["card_recall"] for x in rows),
                "card_precision": mean(x["card_precision"] for x in rows),
                "failed_b": sum(x["failed_b"] for x in rows)}
    generation[name] = {"overall": sc["overall"], "by_type": sc["by_type"], "strict": strict(per_q),
                        "strict_by_type": {t: strict([x for x in per_q if x["type"] == t]) for t in TYPES},
                        "cost_usd": dist([x["cost_usd"] for x in per_q]),
                        "seconds": dist([x["seconds"] for x in per_q]),
                        "validator_retries": sum((x["attempts"] or 1) > 1 for x in per_q),
                        "errors": sum(bool(x["error"]) for x in per_q), "questions": per_q,
                        "answers": {q["id"]: q["run_b"]["answer"] for q in qs}}

# ------------------------------------------------------------------ earlier scored runs
PRIOR = [
    ("scores-2026-11-01.json", "r1 · CLI agent (first run)", "2026-11-01"),
    ("scores-2026-11-01-r2-rescored.json", "r2 · CLI agent + routing/filters", "2026-11-01"),
    ("scores-2026-11-01-r3.json", "r3 · CLI agent + rewriting in tools", "2026-11-01"),
    ("scores-api-2026-11-01.json", "API backend (production pipeline)", "2026-11-01"),
    ("scores-sdk-2026-11-02.json", "SDK backend, effort medium", "2026-11-02"),
    ("scores-sdk-2026-11-02-medium-2.json", "SDK backend, effort medium (repeat)", "2026-11-02"),
    ("scores-sdk-2026-11-02-high.json", "SDK backend, effort high", "2026-11-02"),
    ("model-compare-2026-11-02/scores-A-en.json", "Model compare A · all Opus 5.5", "2026-11-02"),
    ("model-compare-2026-11-02/scores-B-en.json", "Model compare B · all Haiku 5.5", "2026-11-02"),
    ("model-compare-2026-11-02/scores-C-en.json", "Model compare C · Haiku rewrite, Opus agent", "2026-11-02"),
]
prior = []
for f, label, date in PRIOR:
    d = json.loads((ROOT / "eval" / "scores" / f).read_text())
    o, c = d["overall"], d.get("cost_per_answer") or {}
    prior.append({"file": f"eval/scores/{f}", "label": label, "date": date,
                  "precision": o["run_b"]["citation_precision"], "recall": o["run_b"]["must_have_recall"],
                  "not_addressed": o["run_b"]["not_addressed_correct_count"],
                  "grounding_failures": o["grounding_failures"], "failed_questions": o["failed_questions"],
                  "cost_mean": (c.get("cost_usd") or {}).get("mean"),
                  "seconds_mean": (c.get("seconds") or {}).get("mean"),
                  "life_situation_recall": d["by_type"]["life_situation"]["run_b"]["must_have_recall"]})
ra = json.loads((ROOT / "eval/scores/scores-2026-11-01-r3.json").read_text())["run_a_rewrite"]
r1 = json.loads((ROOT / "eval/scores/scores-2026-11-01.json").read_text())["overall"]["run_a"]
prior_retrieval = {"r1 hybrid (no routing, no rewriting)": r1, "r3 hybrid + routing, rewriting off": ra["off"],
                   "r3 hybrid + routing + rewriting": ra["on"]}

OUT.write_text(json.dumps({
    "run_dir": str(RUN_DIR), "answer_key": "origin/eval-key:eval/answer_key.json @ d100d17",
    "n": len(recs), "retrieval": retrieval, "generation": generation,
    "prior_runs": prior, "prior_retrieval": prior_retrieval}, ensure_ascii=False, indent=1))

print(f"{'retriever':16} hit@5  hit@10 rec@10  $mean")
for n, v in retrieval.items():
    o = v["overall"]
    print(f"{n:16} {o['hit@5']:.3f}  {o['hit@10']:.3f}  {o['recall@10']:.3f}  {v['cost_usd']['mean']:.4f}")
print(f"\n{'generator':14} prec   recall NA   ground failB  $mean   s_mean retries cardR  cardP")
for n, v in generation.items():
    o = v["overall"]
    print(f"{n:14} {o['run_b']['citation_precision']:.3f}  {o['run_b']['must_have_recall']:.3f}  "
          f"{o['run_b']['not_addressed_correct_count']}  {o['grounding_failures']:<6} {v['strict']['failed_b']:<6} "
          f"{v['cost_usd']['mean']:.4f}  {v['seconds']['mean']:.1f}  {v['validator_retries']:<7} "
          f"{v['strict']['card_recall']:.3f}  {v['strict']['card_precision']:.3f}")
