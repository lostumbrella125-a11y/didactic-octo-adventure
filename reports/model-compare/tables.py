#!/usr/bin/env python3
"""Print the Markdown tables and side-by-side answers for eval/model-compare.md from the score and
summary files (no model calls).

    python3 reports/model-compare/tables.py [--ids dl-04,tp-01,...] [--ml A,C] > /tmp/tables.md
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "eval/results/model-compare-2026-11-02"
SC = ROOT / "eval/scores/model-compare-2026-11-02"
SUM = ROOT / "reports/model-compare"
CFGS = {"A": "A: current (all Opus 5.5)", "B": "B: all Haiku 5.5", "C": "C: Haiku rewrite + shortcut, Opus agent"}


def load(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def usd(x):
    return f"${x:.4f}"


def tok(t: dict) -> str:
    return " / ".join(f"{t[k]:,}" for k in ("input", "output", "cache_read", "cache_creation"))


def en_table(cfgs: list[str]) -> str:
    rows: list[tuple[str, list[str]]] = []
    sc = {c: load(SC / f"scores-{c}-en.json") for c in cfgs}
    sm = {c: load(SUM / f"summary-{c}-en.json") for c in cfgs}

    def row(name, f):
        rows.append((name, [f(sc[c], sm[c]) for c in cfgs]))

    row("Answers / errors", lambda s, m: f"{m['n']} / {m['errors']}")
    row("**Grounding failures**", lambda s, m: f"**{s['overall']['grounding_failures']}**")
    row("**not_addressed**", lambda s, m: f"**{s['overall']['run_b']['not_addressed_correct_count']}**")
    row("Typo / stored-text mentions", lambda s, m: str(s["stored_text_mentions"]["count"]))
    row("Must-have recall", lambda s, m: pct(s["overall"]["run_b"]["must_have_recall"]))
    row("Citation precision", lambda s, m: pct(s["overall"]["run_b"]["citation_precision"]))
    row("Validator retries (answers) / redacted", lambda s, m: f"{m['attempts_gt1']} / {m['redacted']}")
    row("Direct-lookup shortcut answers", lambda s, m: str(m["direct_lookups"]))
    row("Tool calls per answer (mean)", lambda s, m: f"{m['tool_calls_mean']}")
    row("Model calls: agent / rewrite / direct",
        lambda s, m: f"{m['calls'].get('agent', 0)} / {m['calls'].get('rewrite', 0)} / {m['calls'].get('direct', 0)}")
    row("**Cost per answer, mean** (API prices, 5-min cache writes)", lambda s, m: f"**{usd(m['cost_api_5m']['mean'])}**")
    row("Cost per answer, median / max", lambda s, m: f"{usd(m['cost_api_5m']['median'])} / {usd(m['cost_api_5m']['max'])}")
    row("Cost per answer, mean, with the CLI's 1-hour cache writes",
        lambda s, m: usd(m["cost_cli_1h_writes"]["mean"]))
    row("Cost of 50 answers by call: agent / rewrite / direct",
        lambda s, m: " / ".join(usd(m["cost_api_5m_by_kind_total"].get(k, 0)) for k in ("agent", "rewrite", "direct")))
    row("Tokens per answer (in / out / cache read / cache write)", lambda s, m: tok(m["tokens_mean_per_answer"]))
    head = "| | " + " | ".join(CFGS[c] for c in cfgs) + " |\n|---|" + "---|" * len(cfgs) + "\n"
    return head + "\n".join(f"| {n} | " + " | ".join(v) + " |" for n, v in rows)


def ml_table(cfgs: list[str]) -> str:
    sc = {c: load(SC / f"ml/scores-ml-{c}.json") for c in cfgs}
    sm = {c: load(SUM / f"summary-{c}-ml.json") for c in cfgs}
    head = "| | " + " | ".join(CFGS[c] for c in cfgs) + " |\n|---|" + "---|" * len(cfgs) + "\n"
    rows = []

    def row(name, f):
        rows.append(f"| {name} | " + " | ".join(f(sc[c], sm[c]) for c in cfgs) + " |")

    def langs(s):
        return s["languages"]
    row("Answers / errors", lambda s, m: f"{m['n']} / {m['errors']}")
    row("**Grounding failures** (score.py + cards + script)",
        lambda s, m: "**" + str(sum(lg["grounding_failures"] for lg in langs(s))) + "**")
    row("Language sets ready", lambda s, m: f"{len(s['ready'])}/9" + (f" (not: {', '.join(s['not_ready'])})" if s["not_ready"] else ""))
    row("Answers in the right language", lambda s, m: f"{sum(int(lg['correct_language'].split('/')[0]) for lg in langs(s))}/180")
    row("Recall range across sets (English, same 20)",
        lambda s, m: f"{pct(min(lg['recall'] for lg in langs(s)))}–{pct(max(lg['recall'] for lg in langs(s)))} ({pct(s['english']['recall'])})")
    row("**Cost per answer, mean** (API prices, 5-min cache writes)", lambda s, m: f"**{usd(m['cost_api_5m']['mean'])}**")
    row("Cost per answer, median / max", lambda s, m: f"{usd(m['cost_api_5m']['median'])} / {usd(m['cost_api_5m']['max'])}")
    row("Cost per answer, mean, with the CLI's 1-hour cache writes", lambda s, m: usd(m["cost_cli_1h_writes"]["mean"]))
    row("Tokens per answer (in / out / cache read / cache write)", lambda s, m: tok(m["tokens_mean_per_answer"]))
    per_lang = ["", "Per language (recall / grounding failures / right language):", "",
                "| Language | " + " | ".join(CFGS[c] for c in cfgs) + " |", "|---|" + "---|" * len(cfgs)]
    codes = [lg["language"] for lg in langs(sc[cfgs[0]])]
    for code in codes:
        cells = []
        for c in cfgs:
            lg = next(x for x in langs(sc[c]) if x["language"] == code)
            cells.append(f"{pct(lg['recall'])} / {lg['grounding_failures']} / {lg['correct_language']}")
        per_lang.append(f"| {code} | " + " | ".join(cells) + " |")
    return head + "\n".join(rows) + "\n" + "\n".join(per_lang)


def side_by_side(ids: list[str], cfgs: list[str]) -> str:
    runs = {c: {q["id"]: q for q in load(RES / f"run-{c}-en.json")["questions"]} for c in cfgs}
    scs = {c: {q["id"]: q for q in load(SC / f"scores-{c}-en.json")["questions"]} for c in cfgs}
    sms = {c: load(SUM / f"summary-{c}-en.json")["per_question"] for c in cfgs}
    out = []
    for qid in ids:
        q0 = scs[cfgs[0]][qid]
        out.append(f"### {qid} ({q0['type']}): {q0['question']}\n")
        if q0.get("must_have"):
            out.append(f"Answer key: must have {', '.join(q0['must_have'])}"
                       + (f"; acceptable {', '.join(q0['acceptable'])}" if q0.get("acceptable") else "") + ".\n")
        for c in cfgs:
            r, s, m = runs[c][qid]["run_b"], scs[c][qid], sms[c][qid]
            b = s["run_b"]
            bits = [f"cited {', '.join(b['cited_ids']) or 'none'}"]
            if b.get("missing_must_have"):
                bits.append(f"**missing {', '.join(b['missing_must_have'])}**")
            if b.get("not_addressed_correct") is not None:
                bits.append("not_addressed " + ("ok" if b["not_addressed_correct"] else "**fail**"))
            if s["grounding"]["failures"]:
                bits.append(f"**{s['grounding']['failures']} grounding failure(s)**")
            bits.append(f"{(r.get('metrics') or {}).get('tool_calls', 0)} tool calls")
            bits.append(f"{usd(m['api_5m'])}")
            text = (r.get("answer_rendered") or r.get("error") or "").strip()
            body = "\n".join("> " + line if line else ">" for line in text.splitlines())
            out.append(f"**{CFGS[c]}** ({'; '.join(bits)})\n\n{body}\n")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfgs", default="A,B,C")
    ap.add_argument("--ml", default="")
    ap.add_argument("--ids", default="")
    a = ap.parse_args()
    cfgs = a.cfgs.split(",")
    print("## English table\n\n" + en_table(cfgs) + "\n")
    if a.ml:
        print("## Multilingual table\n\n" + ml_table(a.ml.split(",")) + "\n")
    if a.ids:
        print("## Side by side\n\n" + side_by_side(a.ids.split(","), cfgs))


if __name__ == "__main__":
    main()
