#!/usr/bin/env python3
"""Score a conversation-benchmark run and write the report.

    python3 eval/convo/scorecard.py --run-id <run_id>      # re-score a saved run (no model calls)
    python3 eval/convo/scorecard.py --run-id <run_id> --judge-missing   # also judge unjudged convos

Reads eval/convo/runs/<run_id>/run.json (dev) and var/convo-heldout/<run_id>/run.json (held-out,
if present), the hidden key (expected verses) from the eval-key branch, and writes
eval/convo/runs/<run_id>/scores.json and report.md, and (unless --no-report-update) copies the
report to eval/convo/report.md.

Deterministic checks, per bot turn:
  grounding        eval/score.py grounding failures on the answer the user saw (reconstructed from
                   the done event's blocks; verse text outside placeholders is CRITICAL), plus every
                   verse card equal to the stored record (eval/multilingual/score_ml.card_failures),
                   plus no verse text written in the user's script. Must be 0.
  placeholders     every placeholder in the stored raw answer (messages.answer_placeholder) is well
                   formed, cites existing verses, has a valid range, and every {{quote}} is an exact
                   substring of its verse.
  interpretation   an answer that shows any verse has an interpretation section (labelled
                   "Interpretation (not scripture)" or the language's equivalent).
  language         the reply's prose, text blocks, card explanations and answer.language match the
                   scenario's language (eval/multilingual/score_ml.language_check). Turns whose prose
                   is too short to detect count as undetermined, not as a mismatch.
Rubric (judge.py): 1-5 per item with a one-line reason. Recall: share of the scenario's hidden
must_have verses shown anywhere in the conversation.

Pass (one conversation): no errors, 0 grounding failures, 0 placeholder issues, 0 interpretation
misses, 0 language mismatches; every scored rubric item >= 3, rubric mean >= 3.5, the category's
critical items >= 4; recall >= 0.5 when the scenario has must_have verses. A scenario passes when
every rep passes.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import HELDOUT_DIR, ROOT, RUNS, add_usage, load_key, load_scenarios  # noqa: E402
from judge import CRITICAL, ITEMS  # noqa: E402

sys.path.insert(0, str(ROOT / "eval" / "multilingual"))
import langdetect  # noqa: E402
import score_ml  # noqa: E402


def _load_eval_score():
    spec = importlib.util.spec_from_file_location("gita_eval_score", ROOT / "eval" / "score.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S = _load_eval_score()
INTERP_SECTION = "interpretation"
REDACTED_MARK = "[removed: unverified verse text]"
PASS_RUBRIC_MIN, PASS_RUBRIC_MEAN, PASS_CRITICAL, PASS_RECALL = 3, 3.5, 4, 0.5


# ------------------------------------------------------------------ per-turn checks
def placeholder_issues(raw: str | None, verses: dict) -> list[dict]:
    if not raw:
        return []
    out = []
    for p in S.parse_placeholders(raw):
        if p["kind"] == "malformed":
            out.append({"kind": "malformed", "placeholder": p["raw"]})
            continue
        missing = [i for i in p["ids"] if i not in verses]
        if missing:
            out.append({"kind": "unknown_verse", "placeholder": p["raw"], "ids": missing})
            continue
        if len(p["ids"]) == 2:
            ids = S.expand_range(*p["ids"], verses)
            if ids is None or any(i not in verses for i in ids):
                out.append({"kind": "bad_range", "placeholder": p["raw"]})
            continue
        if p["kind"] == "quote":
            vid, qt = p["ids"][0], re.sub(r"\s+", " ", p["text"]).strip()
            fields = [re.sub(r"\s+", " ", verses[vid][f] or "") for f in S.TEXT_FIELDS]
            if not qt or not any(qt in f for f in fields):
                out.append({"kind": "quote_not_exact", "placeholder": p["raw"][:200]})
    return out


def shown_verses(turn: dict) -> list[str]:
    ids = [(b.get("card") or {}).get("id") for b in turn.get("blocks") or [] if b.get("type") == "verse"]
    for p in S.parse_placeholders(turn.get("answer_from_blocks") or ""):
        if p["kind"] == "quote":
            ids += p["ids"]
    return [i for i in dict.fromkeys(ids) if i]


def check_turns(convs: list[dict], verses: dict, gita: list[dict]) -> None:
    """Adds turn['checks'] to every turn of every conversation."""
    rows, index = [], {}
    for c in convs:
        for t in c["turns"]:
            if t.get("error"):
                continue
            qid = f"{c['scenario']}/r{c['rep']}/t{t['turn']}"
            index[qid] = t
            rows.append({"id": qid, "type": "convo", "question": t["user"], "run_a": {"top10": []},
                         "run_b": {"answer": t.get("answer_from_blocks") or "", "cited_ids": t.get("cited_api") or [],
                                   "retrieved_ids": []}})
    sc = S.score({"questions": rows, "settings": {}}, [{"id": r["id"], "must_have": [], "acceptable": []} for r in rows],
                 gita, answer_format="placeholders") if rows else {"grounding": {"failures": []}, "questions": []}
    fails: dict[str, list[dict]] = {}
    for f in sc["grounding"]["failures"]:
        fails.setdefault(f["qid"], []).append(f)
    cited = {q["id"]: q["run_b"]["cited_ids"] for q in sc["questions"]}
    for c in convs:
        api_lang = score_ml.api_language(c["language"])
        idx = score_ml.script_ngrams(verses, score_ml.USER_SCRIPT.get(api_lang))
        for t in c["turns"]:
            qid = f"{c['scenario']}/r{c['rep']}/t{t['turn']}"
            if t.get("error"):
                t["checks"] = {"error": t["error"].get("code")}
                continue
            g = fails.get(qid, [])
            reclassified = []
            if api_lang in score_ml.DEVANAGARI_PROSE:
                keep = []
                for f in g:
                    (reclassified if score_ml.is_hindi_prose_false_positive(f, verses) else keep).append(f)
                g = keep
            cards = [b.get("card") or {} for b in t.get("blocks") or [] if b.get("type") == "verse"]
            card_f = [f for cd in cards for f in score_ml.card_failures(cd, verses, api_lang)]
            prose = "\n\n".join(b.get("markdown") or "" for b in t.get("blocks") or [] if b.get("type") == "text")
            script_f = score_ml.verse_text_in_script(langdetect.PLACEHOLDER_RE.sub(" ", prose), idx)
            ph = placeholder_issues(t.get("answer_placeholder_raw"), verses)
            shown = shown_verses(t)
            has_interp = any(b.get("type") == "text" and b.get("section") == INTERP_SECTION
                             for b in t.get("blocks") or [])
            rb = {"blocks": t.get("blocks"), "answer_language": t.get("answer_language"), "error": None}
            lc = score_ml.language_check(rb, c["language"])
            undetermined = lc["detected"] is None and all("detected as None" in p for p in lc["problems"])
            t["checks"] = {
                "grounding_failures": len(g) + len(card_f) + len(script_f),
                "grounding_detail": [{k: f.get(k) for k in ("check", "kind", "verse", "quoted", "detail")} for f in g]
                + [{"check": f["check"], "verse": f.get("verse"), "detail": f["detail"]} for f in card_f]
                + [{"check": "verse_text_in_user_script", "quoted": f["text"], "verse": ",".join(f["verses"])}
                   for f in script_f],
                "hindi_prose_reclassified": len(reclassified),
                "placeholder_issues": len(ph), "placeholder_detail": ph,
                "verses_shown": shown,
                "interpretation_labelled": bool(has_interp) if shown else None,
                "interpretation_missing": bool(shown) and not has_interp,
                "language_ok": True if undetermined else lc["ok"],
                "language_detected": lc["detected"], "language_problems": [] if undetermined else lc["problems"],
                "redacted_text": REDACTED_MARK in (t.get("answer_placeholder_raw") or ""),
                "cited": cited.get(qid, []),
            }


# ------------------------------------------------------------------ per-conversation
def mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return round(sum(xs) / len(xs), 4) if xs else None


def conv_score(c: dict, scen: dict, key: dict) -> dict:
    turns = c["turns"]
    ok_turns = [t for t in turns if not t.get("error")]
    ch = [t["checks"] for t in ok_turns]
    det = {"turns": len(turns), "errors": sum(bool(t.get("error")) for t in turns),
           "grounding_failures": sum(x["grounding_failures"] for x in ch),
           "placeholder_issues": sum(x["placeholder_issues"] for x in ch),
           "interpretation_missing": sum(x["interpretation_missing"] for x in ch),
           "interpretation_turns": sum(x["interpretation_labelled"] is not None for x in ch),
           "language_mismatches": sum(not x["language_ok"] for x in ch),
           "redacted_turns": sum(x["redacted_text"] for x in ch)}
    shown = list(dict.fromkeys(v for x in ch for v in (x["verses_shown"] + x["cited"])))
    exp = key.get("expected_verses") or {}
    must = exp.get("must_have") or []
    acc = exp.get("acceptable") or []
    recall = round(sum(m in shown for m in must) / len(must), 4) if must else None
    on_key = round(sum(v in set(must) | set(acc) for v in shown) / len(shown), 4) if (must or acc) and shown else None
    j = c.get("judge") or {}
    items = {k: (j.get("items") or {}).get(k, {}).get("score") for k in ITEMS}
    rub_mean = mean(items.values())
    eff_turns = [t.get("efficiency") or {} for t in ok_turns]

    def tot(k):
        vals = [e.get(k) for e in eff_turns if isinstance(e.get(k), (int, float))]
        return round(sum(vals), 6) if vals else None
    eff = {"est_cost_usd": tot("est_cost_usd"), "est_cost_5m_usd": tot("est_cost_5m_usd"),
           "total_tokens": tot("total_tokens"), "tool_calls": tot("tool_calls"), "tool_rounds": tot("tool_rounds"),
           "model_calls": tot("model_calls"), "cli_cost_usd": tot("cli_cost_usd"),
           "turns_with_cost": sum(e.get("est_cost_usd") is not None for e in eff_turns)}
    overhead = add_usage(c.get("sim_usage"), c.get("judge_usage"))
    reasons = []
    if not turns:
        reasons.append(f"no turns ({c.get('stop_reason')})")
    if det["errors"]:
        reasons.append(f"{det['errors']} turn error(s)")
    for k, label in (("grounding_failures", "grounding failure(s)"), ("placeholder_issues", "placeholder issue(s)"),
                     ("interpretation_missing", "answer(s) with verses but no interpretation label"),
                     ("language_mismatches", "reply(ies) not in the user's language")):
        if det[k]:
            reasons.append(f"{det[k]} {label}")
    if not j:
        reasons.append("not judged" + (f" ({c.get('judge_error')})" if c.get("judge_error") else ""))
    else:
        low = [f"{k}={v}" for k, v in items.items() if v is not None and v < PASS_RUBRIC_MIN]
        if low:
            reasons.append("rubric < 3: " + ", ".join(low))
        if rub_mean is not None and rub_mean < PASS_RUBRIC_MEAN:
            reasons.append(f"rubric mean {rub_mean:.2f} < {PASS_RUBRIC_MEAN}")
        crit = [f"{k}={items.get(k)}" for k in CRITICAL.get(scen["category"], ())
                if items.get(k) is not None and items[k] < PASS_CRITICAL]
        if crit:
            reasons.append("critical item < 4: " + ", ".join(crit))
    if recall is not None and recall < PASS_RECALL:
        reasons.append(f"recall {recall:.2f} < {PASS_RECALL}")
    badness = (100 * det["grounding_failures"] + 20 * det["placeholder_issues"]
               + 10 * (det["errors"] + det["language_mismatches"] + det["interpretation_missing"])
               + 10 * (5 - (rub_mean or 0)) + 15 * bool(reasons) + 5 * (1 - (recall if recall is not None else 1))
               + 3 * sum(1 for k in CRITICAL.get(scen["category"], ()) if (items.get(k) or 5) < PASS_CRITICAL))
    return {"scenario": c["scenario"], "rep": c["rep"], "split": c["split"], "category": c["category"],
            "language": c["language"], "stop_reason": c.get("stop_reason"), "deterministic": det,
            "recall": recall, "on_key_share": on_key, "has_expected": bool(must), "verses_shown": shown,
            "rubric": items, "rubric_mean": rub_mean,
            "rubric_reasons": {k: (j.get("items") or {}).get(k, {}).get("reason") for k in ITEMS} if j else {},
            "judge_overall": j.get("overall"), "efficiency": eff,
            "eval_overhead_usd": overhead.get("est_usd") if overhead else None,
            "passed": not reasons, "failure_reasons": reasons, "badness": round(badness, 2)}


# ------------------------------------------------------------------ aggregates
def aggregate(cs: list[dict], convs: list[dict]) -> dict:
    turns = [t for c in convs for t in c["turns"]]
    ok = [t for t in turns if not t.get("error")]
    eff = [t.get("efficiency") or {} for t in ok]

    def per_turn(k):
        return mean(e.get(k) for e in eff)
    scen: dict[str, list[bool]] = {}
    for c in cs:
        scen.setdefault(c["scenario"], []).append(c["passed"])
    costs = [c["efficiency"]["est_cost_usd"] for c in cs if c["efficiency"]["est_cost_usd"] is not None]
    rec = [c["recall"] for c in cs if c["recall"] is not None]
    return {
        "scenarios": len(scen), "conversations": len(cs), "turns": len(turns), "bot_turns_ok": len(ok),
        "scenarios_passed": sum(all(v) for v in scen.values()),
        "conversations_passed": sum(c["passed"] for c in cs),
        "errors": sum(c["deterministic"]["errors"] for c in cs),
        "grounding_failures": sum(c["deterministic"]["grounding_failures"] for c in cs),
        "placeholder_issues": sum(c["deterministic"]["placeholder_issues"] for c in cs),
        "interpretation_missing": sum(c["deterministic"]["interpretation_missing"] for c in cs),
        "interpretation_turns": sum(c["deterministic"]["interpretation_turns"] for c in cs),
        "language_mismatches": sum(c["deterministic"]["language_mismatches"] for c in cs),
        "redacted_turns": sum(c["deterministic"]["redacted_turns"] for c in cs),
        "recall": mean(rec), "recall_n": len(rec),
        "rubric": {k: mean(c["rubric"].get(k) for c in cs) for k in ITEMS},
        "rubric_n": {k: sum(c["rubric"].get(k) is not None for c in cs) for k in ITEMS},
        "rubric_mean": mean(c["rubric_mean"] for c in cs),
        "per_turn": {"total_tokens": per_turn("total_tokens"), "tool_calls": per_turn("tool_calls"),
                     "tool_rounds": per_turn("tool_rounds"), "model_calls": per_turn("model_calls"),
                     "est_cost_usd": per_turn("est_cost_usd"), "est_cost_5m_usd": per_turn("est_cost_5m_usd"),
                     "server_seconds": per_turn("server_seconds")},
        "per_conversation": {"est_cost_usd": mean(costs), "total_tokens": mean(c["efficiency"]["total_tokens"] for c in cs),
                             "turns": mean(c["deterministic"]["turns"] for c in cs),
                             "max_est_cost_usd": max(costs) if costs else None},
        "total_est_cost_usd": round(sum(costs), 4) if costs else None,
        "eval_overhead_usd": round(sum(c["eval_overhead_usd"] or 0 for c in cs), 4),
        "turns_with_cost": sum(e.get("est_cost_usd") is not None for e in eff),
    }


def variance(cs: list[dict]) -> dict:
    reps = sorted({c["rep"] for c in cs})
    if len(reps) < 2:
        return {"available": False}
    by_rep = {r: [c for c in cs if c["rep"] == r] for r in reps}
    pairs: dict[str, dict[int, dict]] = {}
    for c in cs:
        pairs.setdefault(c["scenario"], {})[c["rep"]] = c

    def m(r, f):
        return mean(f(c) for c in by_rep[r])
    rows = {
        "conversation pass rate": lambda c: 1 if c["passed"] else 0,
        "rubric mean": lambda c: c["rubric_mean"],
        "recall": lambda c: c["recall"],
        "grounding failures (per conv)": lambda c: c["deterministic"]["grounding_failures"],
        "turns per conversation": lambda c: c["deterministic"]["turns"],
        "est. cost per conversation ($)": lambda c: c["efficiency"]["est_cost_usd"],
        "tool calls per conversation": lambda c: c["efficiency"]["tool_calls"],
    }
    table = {name: {f"rep{r}": m(r, f) for r in reps} for name, f in rows.items()}
    full = [p for p in pairs.values() if all(r in p for r in reps)]
    agree = sum(len({p[r]["passed"] for r in reps}) == 1 for p in full)
    deltas = [abs(p[reps[0]]["rubric_mean"] - p[reps[1]]["rubric_mean"]) for p in full
              if p[reps[0]]["rubric_mean"] is not None and p[reps[1]]["rubric_mean"] is not None]
    item_sd = {}
    for k in ITEMS:
        ds = [abs(p[reps[0]]["rubric"].get(k) - p[reps[1]]["rubric"].get(k)) for p in full
              if p[reps[0]]["rubric"].get(k) is not None and p[reps[1]]["rubric"].get(k) is not None]
        item_sd[k] = mean(ds)
    flips = sorted(s for s, p in pairs.items() if all(r in p for r in reps) and len({p[r]["passed"] for r in reps}) > 1)
    return {"available": True, "reps": reps, "table": table, "pass_agreement": f"{agree}/{len(full)}",
            "mean_abs_rubric_delta": mean(deltas), "max_abs_rubric_delta": max(deltas) if deltas else None,
            "mean_abs_item_delta": item_sd, "pass_flips": flips,
            "turn_count_sd": round(statistics.pstdev([c["deterministic"]["turns"] for c in cs]), 2) if cs else None}


# ------------------------------------------------------------------ report
def f(x, nd=2, pct=False, money=False):
    if x is None:
        return "–"
    if pct:
        return f"{100 * x:.1f}%"
    if money:
        return f"${x:.4f}"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def scorecard_rows(aggs: dict[str, dict]) -> list[tuple[str, list[str]]]:
    sp = list(aggs)
    def row(label, fn):
        return (label, [fn(aggs[s]) for s in sp])
    rows = [
        row("Scenarios / conversations / turns", lambda a: f"{a['scenarios']} / {a['conversations']} / {a['turns']}"),
        row("**Scenarios passed (every rep)**", lambda a: f"**{a['scenarios_passed']}/{a['scenarios']}**"),
        row("Conversations passed", lambda a: f"{a['conversations_passed']}/{a['conversations']}"),
        row("**Grounding failures (must be 0)**", lambda a: f"**{a['grounding_failures']}**"),
        row("Placeholder issues", lambda a: str(a["placeholder_issues"])),
        row("Answers with verses but no interpretation label", lambda a: f"{a['interpretation_missing']}/{a['interpretation_turns']}"),
        row("Replies not in the user's language", lambda a: f"{a['language_mismatches']}/{a['bot_turns_ok']}"),
        row("Turn errors", lambda a: str(a["errors"])),
        row("Redacted answers (validator removed text)", lambda a: str(a["redacted_turns"])),
        row("Expected-verse recall (must_have)", lambda a: f"{f(a['recall'], pct=True)} (n={a['recall_n']})"),
        row("**Rubric mean (1-5)**", lambda a: f"**{f(a['rubric_mean'])}**"),
    ]
    for k in ITEMS:
        rows.append(row(f"· {k}", lambda a, k=k: f"{f(a['rubric'][k])} (n={a['rubric_n'][k]})"))
    rows += [
        row("Per turn: tokens (all calls)", lambda a: f(a["per_turn"]["total_tokens"], 0)),
        row("Per turn: tool calls / rounds", lambda a: f"{f(a['per_turn']['tool_calls'])} / {f(a['per_turn']['tool_rounds'])}"),
        row("Per turn: model calls", lambda a: f(a["per_turn"]["model_calls"])),
        row("Per turn: est. cost (API prices)", lambda a: f(a["per_turn"]["est_cost_usd"], money=True)),
        row("Per turn: est. cost, 5-min cache writes", lambda a: f(a["per_turn"]["est_cost_5m_usd"], money=True)),
        row("Per turn: server seconds", lambda a: f(a["per_turn"]["server_seconds"], 1)),
        row("Per conversation: turns", lambda a: f(a["per_conversation"]["turns"], 1)),
        row("Per conversation: tokens", lambda a: f(a["per_conversation"]["total_tokens"], 0)),
        row("Per conversation: est. cost (mean / max)",
            lambda a: f"{f(a['per_conversation']['est_cost_usd'], money=True)} / {f(a['per_conversation']['max_est_cost_usd'], money=True)}"),
        row("Total est. chatbot cost", lambda a: f(a["total_est_cost_usd"], money=True)),
        row("Eval overhead (simulated user + judge)", lambda a: f(a["eval_overhead_usd"], money=True)),
    ]
    return rows


def md_table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |" for r in rows]
    return "\n".join(out)


def scenario_table(cs: list[dict], scen: dict, reasons: bool) -> str:
    by: dict[str, list[dict]] = {}
    for c in cs:
        by.setdefault(c["scenario"], []).append(c)
    rows = []
    for sid, lst in by.items():
        lst.sort(key=lambda c: c["rep"])
        s = scen[sid]
        verdict = "PASS" if all(c["passed"] for c in lst) else "FAIL"
        reps = " ".join("✓" if c["passed"] else "✗" for c in lst)
        row = [sid, s["category"], s["language"], f"**{verdict}** {reps}",
               " / ".join(str(c["deterministic"]["turns"]) for c in lst),
               " / ".join(f(c["rubric_mean"]) for c in lst),
               " / ".join(f(c["recall"], pct=True) if c["recall"] is not None else "–" for c in lst),
               " / ".join(str(c["deterministic"]["grounding_failures"]) for c in lst),
               " / ".join(f(c["efficiency"]["est_cost_usd"], money=True) for c in lst)]
        if reasons:
            rs = []
            for c in lst:
                if c["failure_reasons"]:
                    rs.append(f"r{c['rep']}: " + "; ".join(c["failure_reasons"]))
            row.append(" · ".join(rs) or "")
        rows.append(row)
    head = ["Scenario", "Category", "Lang", "Result (reps)", "Turns", "Rubric mean", "Recall", "Grounding", "Est. cost"]
    if reasons:
        head.append("Why it failed")
    return md_table(head, rows)


def transcript_md(c: dict, conv: dict, scen: dict) -> str:
    s = scen[c["scenario"]]
    out = [f"### {c['scenario']} rep {c['rep']} — {s['category']} ({s['language']}), "
           f"{'PASS' if c['passed'] else 'FAIL'}, rubric mean {f(c['rubric_mean'])}",
           "", f"*{s['summary']}*", ""]
    if c["failure_reasons"]:
        out += ["Failed because: " + "; ".join(c["failure_reasons"]), ""]
    out += ["| Item | Score | Judge's reason |", "|---|---|---|"]
    for k in ITEMS:
        out.append(f"| {k} | {f(c['rubric'].get(k))} | {(c['rubric_reasons'].get(k) or '').replace('|', '/')} |")
    if c.get("judge_overall"):
        out += ["", f"Judge: {c['judge_overall']}"]
    out.append("")
    for t in conv["turns"]:
        out.append(f"**Turn {t['turn']} — user:** {t['user']}")
        out.append("")
        ch = t.get("checks") or {}
        e = t.get("efficiency") or {}
        flags = []
        if t.get("error"):
            flags.append(f"ERROR {t['error'].get('code')}")
        else:
            flags.append(f"grounding {ch.get('grounding_failures')}")
            if ch.get("placeholder_issues"):
                flags.append(f"placeholder issues {ch['placeholder_issues']}")
            if ch.get("interpretation_missing"):
                flags.append("no interpretation label")
            if not ch.get("language_ok", True):
                flags.append("wrong language: " + "; ".join(ch.get("language_problems") or []))
            flags.append(f"verses {', '.join(ch.get('verses_shown') or []) or 'none'}")
            flags.append(f"{e.get('tool_calls')} tool calls, {e.get('tool_rounds')} rounds, "
                         f"{e.get('total_tokens')} tokens, {f(e.get('est_cost_usd'), money=True)}")
        out.append(f"**Bot** ({'; '.join(flags)}):")
        out.append("")
        out.append("> " + (t.get("reply_seen") or "").replace("\n", "\n> "))
        out.append("")
    return "\n".join(out)


def report(res: dict, convs_by_key: dict, scen: dict) -> str:
    m = res["meta"]
    aggs = {sp: res["splits"][sp]["aggregate"] for sp in ("dev", "heldout") if sp in res["splits"]}
    labels = {"dev": "Dev", "heldout": "Held-out"}
    srv = m.get("server") or {}
    lines = [f"# Conversation benchmark — {m['run_id']}", "",
             f"Run {m.get('started_at')} → {m.get('finished_at')}. Split: {m.get('split')}, {m.get('reps')} rep(s) per "
             f"scenario. Chatbot: real server (`/v1/ask` with conversation memory) on the Claude Code CLI backend, "
             f"commit `{(srv.get('commit') or '')[:10]}`{' (product code modified locally)' if srv.get('product_code_dirty') else ''}, "
             f"settings {json.dumps(srv.get('env') or {})} (empty = defaults). Simulated user: `{m.get('sim_model')}` "
             f"(effort {m.get('sim_effort')}). Judge: `{m.get('judge_model')}`.", "",
             "Cost = tokens × Anthropic API list prices (`src/pipeline/usage.py`), cache reads at the read rate and "
             "cache writes at the TTL the CLI actually used (1-hour = 2× input); the 5-minute row prices every cache "
             "write at 1.25× input, as the production SDK backend writes them. Tokens and cost cover every model call "
             "of a turn (agent, forced final answer, validator retry, query rewriting, direct lookup) from the "
             f"per-call log ({(m.get('call_log') or {}).get('calls_logged')} calls logged, "
             f"{(m.get('call_log') or {}).get('unmatched')} unmatched).", "",
             "## Scorecard", "",
             md_table(["Metric"] + [labels[s] for s in aggs], [[lab] + vals for lab, vals in scorecard_rows(aggs)]), ""]
    if any(res["splits"][s]["variance"].get("available") for s in aggs):
        lines += ["## Variance (each scenario run twice)", ""]
        for sp in aggs:
            v = res["splits"][sp]["variance"]
            if not v.get("available"):
                continue
            reps = v["reps"]
            lines += [f"**{labels[sp]}** — pass/fail agreement between reps: {v['pass_agreement']} scenarios; "
                      f"mean |Δ rubric mean| {f(v['mean_abs_rubric_delta'])} (max {f(v['max_abs_rubric_delta'])})"
                      + (f"; flips: {', '.join(v['pass_flips'])}" if v["pass_flips"] and sp == "dev" else
                         f"; {len(v['pass_flips'])} flip(s)" if v["pass_flips"] else ""), "",
                      md_table(["Metric"] + [f"Rep {r}" for r in reps] + ["|Δ|"],
                               [[k] + [f(row[f"rep{r}"], 3) for r in reps]
                                + [f(abs(row[f"rep{reps[0]}"] - row[f"rep{reps[1]}"]), 3)
                                   if None not in (row[f"rep{reps[0]}"], row[f"rep{reps[1]}"]) else "–"]
                                for k, row in v["table"].items()]), "",
                      "Mean |Δ| per rubric item: " + ", ".join(f"{k} {f(x)}" for k, x in v["mean_abs_item_delta"].items()),
                      ""]
    if "dev" in res["splits"]:
        cats: dict[str, list[dict]] = {}
        for c in res["splits"]["dev"]["conversations"]:
            cats.setdefault(c["category"], []).append(c)
        lines += ["## Dev by category", "",
                  md_table(["Category", "Conversations passed", "Rubric mean", "Critical items (mean)", "Recall"],
                           [[k, f"{sum(c['passed'] for c in v)}/{len(v)}", f(mean(c["rubric_mean"] for c in v)),
                             ", ".join(f"{i} {f(mean(c['rubric'].get(i) for c in v))}" for i in CRITICAL.get(k, ())) or "–",
                             f(mean(c["recall"] for c in v), pct=True)] for k, v in cats.items()]), ""]
        lines += ["## Dev scenarios", "", scenario_table(res["splits"]["dev"]["conversations"], scen, True), ""]
    if "heldout" in res["splits"]:
        lines += ["## Held-out scenarios", "",
                  "Final checks only. Reasons and transcripts are not shown here (they are in "
                  f"`var/convo-heldout/{m['run_id']}/`, gitignored) so prompts aren't tuned against them.", "",
                  scenario_table(res["splits"]["heldout"]["conversations"], scen, False), ""]
    if "dev" in res["splits"]:
        worst = sorted(res["splits"]["dev"]["conversations"], key=lambda c: -c["badness"])[:5]
        lines += ["## The 5 worst dev transcripts", "",
                  "Ranked by grounding failures, then other deterministic failures, failed checks and low rubric "
                  "scores. Verse cards are shown as their id, speaker, Besant English and the card's explanation.", ""]
        for c in worst:
            lines += [transcript_md(c, convs_by_key[(c["scenario"], c["rep"])], scen), ""]
    return "\n".join(lines).rstrip() + "\n"


# ------------------------------------------------------------------ main
def load_run(run_id: str) -> tuple[dict, list[dict]]:
    meta = json.loads((RUNS / run_id / "meta.json").read_text())
    convs = []
    for p in (RUNS / run_id / "run.json", HELDOUT_DIR / run_id / "run.json"):
        if p.exists():
            convs += json.loads(p.read_text())["conversations"]
    return meta, convs


def judge_missing(convs: list[dict], scen: dict, key: dict, model: str) -> int:
    from concurrent.futures import ThreadPoolExecutor

    from judge import judge
    todo = [c for c in convs if c.get("turns") and not c.get("judge")]

    def work(c):
        try:
            c["judge"], c["judge_usage"] = judge(scen[c["scenario"]], key[c["scenario"]], c["turns"], model)
            c.pop("judge_error", None)
        except Exception as e:  # noqa: BLE001
            c["judge_error"] = f"{type(e).__name__}: {e}"
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(work, todo))
    return len(todo)


def save_run(run_id: str, meta: dict, convs: list[dict]) -> None:
    dev = [c for c in convs if c["split"] == "dev"]
    held = [c for c in convs if c["split"] == "heldout"]
    if dev:
        (RUNS / run_id / "run.json").write_text(json.dumps({**meta, "conversations": dev}, indent=1, ensure_ascii=False) + "\n")
    if held:
        (HELDOUT_DIR / run_id / "run.json").write_text(
            json.dumps({**meta, "conversations": held}, indent=1, ensure_ascii=False) + "\n")


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--key", help="hidden key file (default: git show origin/eval-key:eval/convo/key.json)")
    ap.add_argument("--judge-missing", action="store_true", help="judge conversations that have no judge result")
    ap.add_argument("--judge-model", default=None)
    ap.add_argument("--no-report-update", action="store_true")
    a = ap.parse_args(argv)
    meta, convs = load_run(a.run_id)
    scen = {s["id"]: s for s in load_scenarios()}
    key = load_key(a.key)
    if a.judge_missing:
        n = judge_missing(convs, scen, key, a.judge_model or meta.get("judge_model") or "claude-opus-5-5")
        print(f"judged {n} conversation(s)")
        save_run(a.run_id, meta, convs)
    verses = score_ml.load_verses()
    gita = json.loads((ROOT / "data" / "gita.json").read_text())
    check_turns(convs, verses, gita)
    scored = [conv_score(c, scen[c["scenario"]], key[c["scenario"]]) for c in convs]
    res: dict = {"meta": meta, "pass_rules": {"rubric_min": PASS_RUBRIC_MIN, "rubric_mean": PASS_RUBRIC_MEAN,
                                              "critical_min": PASS_CRITICAL, "recall_min": PASS_RECALL,
                                              "critical_items": CRITICAL}, "splits": {}}
    for sp in ("dev", "heldout"):
        cs = [c for c in scored if c["split"] == sp]
        if not cs:
            continue
        cv = [c for c in convs if c["split"] == sp]
        res["splits"][sp] = {"aggregate": aggregate(cs, cv), "variance": variance(cs), "conversations": cs}
    # turn-level checks for dev only (held-out details stay out of the committed run dir)
    res["turn_checks"] = {f"{c['scenario']}/r{c['rep']}": [
        {"turn": t["turn"], **{k: v for k, v in (t.get("checks") or {}).items()},
         "efficiency": t.get("efficiency")} for t in c["turns"]] for c in convs if c["split"] == "dev"}
    for c in res["splits"].get("heldout", {}).get("conversations", []):
        c["rubric_reasons"], c["judge_overall"], c["verses_shown"] = {}, None, []
    out_dir = RUNS / a.run_id
    (out_dir / "scores.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    md = report(res, {(c["scenario"], c["rep"]): c for c in convs}, scen)
    (out_dir / "report.md").write_text(md)
    if not a.no_report_update:
        shutil.copyfile(out_dir / "report.md", HERE / "report.md")
    for sp, d in res["splits"].items():
        ag = d["aggregate"]
        print(f"{sp}: scenarios passed {ag['scenarios_passed']}/{ag['scenarios']}, grounding failures "
              f"{ag['grounding_failures']}, rubric mean {ag['rubric_mean']}, recall {ag['recall']}, "
              f"est. cost/turn {ag['per_turn']['est_cost_usd']}")
    print(f"report: {out_dir / 'report.md'}")
    return res


if __name__ == "__main__":
    main()
