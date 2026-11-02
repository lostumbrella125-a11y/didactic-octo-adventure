#!/usr/bin/env python3
"""Show two conversation-benchmark runs side by side.

    python3 eval/convo/compare.py <run_id_A> <run_id_B> [--out compare.md]

Reads eval/convo/runs/<run_id>/scores.json for both runs (score them first with run.py or
scorecard.py) and prints a Markdown comparison: the scorecard per split (A, B, B - A), then every
scenario's result, rubric mean, recall and est. cost in both runs, and the scenarios whose result
changed. Held-out rows show results only, as in the report.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import RUNS  # noqa: E402
from judge import ITEMS  # noqa: E402
from scorecard import f, md_table, mean  # noqa: E402

# (label, getter, higher_is_better, kind)
METRICS = [
    ("Scenarios passed", lambda a: a["scenarios_passed"], True, "int"),
    ("Conversations passed", lambda a: a["conversations_passed"], True, "int"),
    ("Grounding failures (must be 0)", lambda a: a["grounding_failures"], False, "int"),
    ("Placeholder issues", lambda a: a["placeholder_issues"], False, "int"),
    ("Missing interpretation labels", lambda a: a["interpretation_missing"], False, "int"),
    ("Language mismatches", lambda a: a["language_mismatches"], False, "int"),
    ("Turn errors", lambda a: a["errors"], False, "int"),
    ("Recall (must_have)", lambda a: a["recall"], True, "pct"),
    ("Rubric mean", lambda a: a["rubric_mean"], True, "num"),
    *[(f"· {k}", (lambda a, k=k: a["rubric"][k]), True, "num") for k in ITEMS],
    ("Per turn: tokens", lambda a: a["per_turn"]["total_tokens"], False, "int0"),
    ("Per turn: tool calls", lambda a: a["per_turn"]["tool_calls"], False, "num"),
    ("Per turn: tool rounds", lambda a: a["per_turn"]["tool_rounds"], False, "num"),
    ("Per turn: model calls", lambda a: a["per_turn"]["model_calls"], False, "num"),
    ("Per turn: est. cost", lambda a: a["per_turn"]["est_cost_usd"], False, "usd"),
    ("Per turn: est. cost (5-min cache)", lambda a: a["per_turn"]["est_cost_5m_usd"], False, "usd"),
    ("Per turn: server seconds", lambda a: a["per_turn"]["server_seconds"], False, "num"),
    ("Per conversation: est. cost", lambda a: a["per_conversation"]["est_cost_usd"], False, "usd"),
    ("Per conversation: turns", lambda a: a["per_conversation"]["turns"], None, "num"),
    ("Total est. chatbot cost", lambda a: a["total_est_cost_usd"], False, "usd"),
]


def fmt(x, kind):
    if x is None:
        return "–"
    return {"pct": lambda: f(x, pct=True), "usd": lambda: f(x, money=True), "int0": lambda: f"{x:.0f}",
            "int": lambda: str(x)}.get(kind, lambda: f(x))()


def delta(a, b, kind, better):
    if a is None or b is None:
        return "–"
    d = b - a
    if kind == "pct":
        s = f"{100 * d:+.1f} pt"
    elif kind == "usd":
        s = f"{d:+.4f}" + (f" ({100 * d / a:+.0f}%)" if a else "")
    elif kind in ("int", "int0"):
        s = f"{d:+.0f}"
    else:
        s = f"{d:+.2f}"
    if better is not None and abs(d) > 1e-12:
        s += " ✓" if (d > 0) == better else " ✗"
    return s


def load(run_id: str) -> dict:
    p = RUNS / run_id / "scores.json"
    if not p.exists():
        raise SystemExit(f"{p} not found (score the run first: python3 eval/convo/scorecard.py --run-id {run_id})")
    return json.loads(p.read_text())


def scen_rows(sa: dict, sb: dict, split: str) -> tuple[list[list[str]], list[str]]:
    def by(s):
        out: dict[str, list[dict]] = {}
        for c in s["splits"].get(split, {}).get("conversations", []):
            out.setdefault(c["scenario"], []).append(c)
        return out
    a, b = by(sa), by(sb)
    rows, changed = [], []
    for sid in list(dict.fromkeys([*a, *b])):
        ca, cb = a.get(sid, []), b.get(sid, [])

        def res(cs):
            return ("PASS" if all(c["passed"] for c in cs) else "FAIL") + f" {sum(c['passed'] for c in cs)}/{len(cs)}" \
                if cs else "–"
        ra, rb = res(ca), res(cb)
        if ra.split()[0] != rb.split()[0]:
            changed.append(f"{sid}: {ra} → {rb}")
        ma, mb = mean(c["rubric_mean"] for c in ca), mean(c["rubric_mean"] for c in cb)
        rows.append([sid, (ca or cb)[0]["category"], ra, rb, f(ma), f(mb),
                     f"{mb - ma:+.2f}" if None not in (ma, mb) else "–",
                     f(mean(c["recall"] for c in ca), pct=True), f(mean(c["recall"] for c in cb), pct=True),
                     f(mean(c["efficiency"]["est_cost_usd"] for c in ca), money=True),
                     f(mean(c["efficiency"]["est_cost_usd"] for c in cb), money=True)])
    return rows, changed


def compare(ra: str, rb: str) -> str:
    sa, sb = load(ra), load(rb)
    lines = [f"# Conversation benchmark: {ra} (A) vs {rb} (B)", ""]
    for label, s in (("A", sa), ("B", sb)):
        m = s["meta"]
        srv = m.get("server") or {}
        lines.append(f"- **{label}** `{m['run_id']}`: {m.get('started_at')}, split {m.get('split')}, {m.get('reps')} reps, "
                     f"commit `{(srv.get('commit') or '')[:10]}`{' (dirty)' if srv.get('product_code_dirty') else ''}, "
                     f"settings {json.dumps(srv.get('env') or {})}, sim `{m.get('sim_model')}`, judge `{m.get('judge_model')}`")
    if sa["meta"].get("sim_model") != sb["meta"].get("sim_model") or sa["meta"].get("judge_model") != sb["meta"].get("judge_model"):
        lines.append("- **Warning:** the simulated user or judge model differs between the runs; rubric changes "
                     "are not comparable.")
    lines.append("")
    for split, name in (("dev", "Dev"), ("heldout", "Held-out")):
        if split not in sa["splits"] and split not in sb["splits"]:
            continue
        aa = sa["splits"].get(split, {}).get("aggregate")
        ab = sb["splits"].get(split, {}).get("aggregate")
        lines += [f"## {name}", ""]
        if not aa or not ab:
            lines += [f"Only in {'B' if not aa else 'A'}.", ""]
            continue
        rows = [[lab, fmt(g(aa), k), fmt(g(ab), k), delta(g(aa), g(ab), k, better)] for lab, g, better, k in METRICS]
        lines += [md_table(["Metric", "A", "B", "B − A"], rows), ""]
        va, vb = sa["splits"][split]["variance"], sb["splits"][split]["variance"]
        if va.get("available") and vb.get("available"):
            lines += [f"Rep-to-rep noise: mean |Δ rubric mean| A {f(va['mean_abs_rubric_delta'])}, "
                      f"B {f(vb['mean_abs_rubric_delta'])}; pass agreement A {va['pass_agreement']}, "
                      f"B {vb['pass_agreement']}. Differences smaller than this are within noise.", ""]
        srows, changed = scen_rows(sa, sb, split)
        lines += [f"### {name} scenarios", "",
                  md_table(["Scenario", "Category", "A", "B", "Rubric A", "Rubric B", "Δ", "Recall A", "Recall B",
                            "Cost/conv A", "Cost/conv B"], srows), ""]
        lines += ["Result changed: " + ("; ".join(changed) if changed else "none"), ""]
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("run_a")
    ap.add_argument("run_b")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    md = compare(a.run_a, a.run_b)
    if a.out:
        Path(a.out).write_text(md)
        print(f"wrote {a.out}")
    else:
        print(md)


if __name__ == "__main__":
    main()
