#!/usr/bin/env python3
"""Model comparison: run an eval question file through the answer pipeline's CLI backend with one
model configuration, in process (no HTTP server), and write a results file eval/score.py and
eval/multilingual/score_ml.py read unchanged.

    PYTHONPATH=src:eval python3 eval/model_compare/run.py --config A \
        --questions eval/questions.json --out eval/results/model-compare/A/run-en.json --workers 5

Configurations (CLI backend only; every model call is a `claude -p --model ...` process):

    A  current model for every call: agent loop, query rewriting, direct lookup = claude-opus-5-5
    B  claude-haiku-5-5 for every call
    C  claude-haiku-5-5 for query rewriting and the direct-lookup shortcut; claude-opus-5-5 for the agent loop

ANTHROPIC_API_KEY is removed from the environment before anything starts (and GITA_REWRITER=cli is
set), so no call can go to the Anthropic API directly; everything goes through the Claude Code CLI.

Per question: AnswerRequest(question, Profile(language=<file's language>), history=[]) through
pipeline.create_pipeline({"backend": "cli", ...}).stream(); the Done event's blocks are turned into
the placeholder answer exactly as eval/api_run.py does (so the scoring matches the earlier API run).
run_b.metrics keeps: tool calls/rounds, attempts, validator errors per attempt, redaction, direct
lookup, tokens per model, and the **estimated** API cost (tokens x list price, pipeline.usage).
The CLI's own time and cost figures are not stored. Records are written per question to
<out>.parts/ so an interrupted run resumes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "eval")]

os.environ.pop("ANTHROPIC_API_KEY", None)  # CLI backend only, never the API key
os.environ["GITA_REWRITER"] = "cli"

from api_run import placeholder_answer, rendered_text, load_verses, run_a_from_file  # noqa: E402

from pipeline import create_pipeline  # noqa: E402
from pipeline.interface import AnswerRequest, Done, PipelineError, Profile  # noqa: E402
from pipeline.usage import estimate_cost  # noqa: E402

OPUS, HAIKU = "claude-opus-5-5", "claude-haiku-5-5"
CONFIGS = {
    "A": {"label": "A: current model (Opus 5.5) for every call", "model": OPUS, "rewrite_model": OPUS, "direct_model": OPUS},
    "B": {"label": "B: Haiku 5.5 for every call", "model": HAIKU, "rewrite_model": HAIKU, "direct_model": HAIKU},
    "C": {"label": "C: Haiku 5.5 for rewriting + direct lookup, Opus 5.5 for the agent loop",
          "model": OPUS, "rewrite_model": HAIKU, "direct_model": HAIKU},
}
INFRA_TRIES = 3  # retries only for infrastructure failures (CLI crash / no result / timeout)


def one(pipe, q: dict, lang: str, verses: dict) -> dict:
    rb: dict = {}
    for attempt in range(1, INFRA_TRIES + 1):
        events = list(pipe.stream(AnswerRequest(question=q["question"], profile=Profile(language=lang), history=[])))
        last = events[-1]
        rb = {"infra_tries": attempt}
        if isinstance(last, Done):
            m = dict(last.metrics)
            rb.update(error=None, blocks=last.blocks, answer_language=last.language, cited_ids_api=last.cited,
                      answer_placeholder_pipeline=last.answer_placeholder, metrics=m)
            break
        assert isinstance(last, PipelineError), last
        rb.update(error={"code": last.code, "message": last.message, "internal": last.internal[:2000]},
                  blocks=[], metrics=dict(last.metrics))
        time.sleep(5)
    blocks = rb.get("blocks") or []
    rb["answer"] = placeholder_answer(blocks, verses) if not rb.get("error") else ""
    rb["answer_rendered"] = rendered_text(blocks)
    rb["cited_ids"] = rb.get("cited_ids_api") or []
    rb["retrieved_ids"] = []
    m = rb["metrics"]
    tbm = m.get("tokens_by_model") or {}
    est = estimate_cost(tbm)  # cache writes at the 5-minute rate, as the production API backend caches
    est_ttl = estimate_cost(tbm, "as_used")  # cache writes at the TTL the CLI actually used (1 hour)
    tool_calls = m.get("tool_calls") or []
    rb["metrics"] = {
        "tool_calls": len(tool_calls), "tool_call_names": tool_calls, "tool_rounds": m.get("tool_rounds"),
        "forced_final_answer": m.get("forced_final_answer"), "attempts": m.get("attempts"),
        "validator_errors": m.get("validator_errors"),
        "validator_rejections": sum(1 for errs in (m.get("validator_errors") or []) if errs),
        "redacted": m.get("redacted"), "direct_lookup": m.get("direct_lookup"),
        "model_calls": m.get("model_calls"), "rewrite_calls": m.get("rewrite_calls"),
        "tokens_by_model": tbm, "rewrite_tokens_by_model": m.get("rewrite_tokens_by_model") or {},
        "total_tokens": sum(sum(v for k, v in t.items() if k != "cache_creation_1h") for t in tbm.values()),
        "est_cost_usd": est["usd"], "est_cost_by_model": est["by_model"],
        "est_cost_usd_1h_cache_writes": est_ttl["usd"], "unpriced_models": est["unpriced"],
        "answer_script": m.get("answer_script"), "render_events": m.get("render_events"),
        "source": "pipeline cli backend (in process)",
    }
    return rb


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, choices=sorted(CONFIGS))
    ap.add_argument("--questions", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--ids", help="comma-separated ids (default: all)")
    ap.add_argument("--run-a-from", default=str(ROOT / "eval/results/run-2026-11-01-r3.json"),
                    help="Run A (retrieval only) is not part of this comparison; copied so score.py has run_a.top10")
    a = ap.parse_args(argv)

    cfg = CONFIGS[a.config]
    qs = json.loads(Path(a.questions).read_text())
    if a.ids:
        want = set(a.ids.split(","))
        qs = [q for q in qs if q["id"] in want or q.get("base_id") in want]
    langs = {q.get("language") or "en" for q in qs}
    assert len(langs) == 1, langs
    lang = langs.pop()
    eval_lang = sorted({q.get("eval_language") or lang for q in qs})[0]
    verses = load_verses(ROOT / "data" / "gita.sqlite")
    ra = run_a_from_file(a.run_a_from)
    pipe = create_pipeline({"backend": "cli", "model": cfg["model"], "rewrite_model": cfg["rewrite_model"],
                            "direct_model": cfg["direct_model"], "timeout_s": 900})
    out = Path(a.out)
    parts = out.with_suffix(".parts")
    parts.mkdir(parents=True, exist_ok=True)
    lock, n = threading.Lock(), [0]

    def work(q):
        f = parts / f"{q['id']}.json"
        if f.exists():
            return json.loads(f.read_text())
        rb = one(pipe, q, lang, verses)
        f.write_text(json.dumps(rb, ensure_ascii=False, indent=1))
        with lock:
            n[0] += 1
            m = rb["metrics"]
            print(f"[{a.config} {eval_lang} {n[0]}/{len(qs)}] {q['id']}: "
                  f"{(rb.get('error') or {}).get('code') or 'ok'} tools={m['tool_calls']} "
                  f"rejections={m['validator_rejections']} est=${m['est_cost_usd']:.4f}", flush=True)
        return rb

    with ThreadPoolExecutor(a.workers) as ex:
        rbs = list(ex.map(work, qs))

    out_q = []
    for q, rb in zip(qs, rbs, strict=True):
        base = q.get("base_id") or q["id"]
        out_q.append({"id": base, "type": q["type"], "question": q["question"], "language": lang,
                      "eval_language": q.get("eval_language") or lang,
                      "run_a": ra.get(base) or {"top10": []}, "run_b": rb})
    claude_version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    res = {
        "run_date": dt.date.today().isoformat(), "run_id": f"model-compare-{a.config}-{eval_lang}",
        "source": "pipeline-cli",
        "settings": {
            "config": a.config, "label": cfg["label"],
            "models": {"agent_loop": cfg["model"], "query_rewriting": cfg["rewrite_model"],
                       "direct_lookup": cfg["direct_model"]},
            "backend": "cli (Claude Code CLI " + claude_version + "); ANTHROPIC_API_KEY unset",
            "questions_file": a.questions, "question_count": len(out_q), "language": lang,
            "eval_language": eval_lang, "workers": a.workers,
            "run_a": {"computed": True, "source": a.run_a_from,
                      "note": "copied; Run A (retrieval only) is not part of the model comparison"},
            "cost_note": ("est_cost_usd is an estimate: tokens per model (from the CLI's modelUsage) x the Anthropic "
                          "API list price (src/pipeline/usage.py), cache writes at the 5-minute rate. It is not what "
                          "the CLI reported. est_cost_usd_1h_cache_writes prices cache writes at the 1-hour rate the "
                          "CLI used."),
        },
        "questions": out_q,
    }
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print("wrote", out, "errors:", [q["id"] for q in out_q if q["run_b"].get("error")])


if __name__ == "__main__":
    main()
