#!/usr/bin/env python3
"""Score the model-comparison runs and build the comparison table, dashboard and reading file.

    python3 eval/model_compare/compare.py score  --key /tmp/answer_key.json
    python3 eval/model_compare/compare.py report --recommendation eval/model_compare/recommendation.md

Layout (R = eval/results/model-compare-2026-11-01):
    R/<config>/run-en.json            English, 50 questions        (eval/model_compare/run.py)
    R/<config>/ml/run-<code>.json      9 language sets x 20 questions (only configs that pass English)
    eval/scores/model-compare-2026-11-01/<config>-en.json, <config>-ml.{json,md}
Outputs of `report`:
    eval/scores/model-compare-2026-11-01/summary.json
    reports/model-compare-2026-11-01.html   (one table + the recommendation)
    eval/model-compare.md                   (10 life-situation answers per configuration, side by side)

English pass bar (the bar used before, VERIFICATION.md): grounding failures 0, must_have recall
>= 95%, not_addressed 5/5, answers mentioning typos / stored text 0. Multilingual pass bar
(score_ml.py): per language 0 grounding failures, every answer in the correct language, every
question answered, recall within 10 points of the same configuration's English run.

Cost is an estimate only: tokens per model x API list price (pipeline.usage.estimate_cost). Time
and the CLI's own cost figures are not reported.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "eval" / "model_compare")]
from pipeline.usage import PRICES, estimate_cost  # noqa: E402
from run import CONFIGS  # noqa: E402

DATE = "2026-11-01"
R = ROOT / "eval" / "results" / f"model-compare-{DATE}"
S = ROOT / "eval" / "scores" / f"model-compare-{DATE}"
DASH = ROOT / "reports" / f"model-compare-{DATE}.html"
MD = ROOT / "eval" / "model-compare.md"
ML_CODES = ["hi", "hi-Latn", "ta", "te", "kn", "ml", "mr", "bn", "gu"]
KEY_LABEL = "origin/eval-key:eval/answer_key.json"

# 10 life-situation answers per configuration for eval/model-compare.md: 4 English, 3 Hindi, 3 Tamil.
# The multilingual set has 6 life-situation questions (ls-01, 02, 05, 07, 12, 13); each one shown
# here appears in at least two of the three languages, so the same question can be compared.
READING = [("en", "ls-01"), ("en", "ls-05"), ("en", "ls-07"), ("en", "ls-12"),
           ("hi", "ls-01"), ("hi", "ls-05"), ("hi", "ls-13"),
           ("ta", "ls-02"), ("ta", "ls-07"), ("ta", "ls-12")]
LANG_NAME = {"en": "English", "hi": "Hindi", "ta": "Tamil"}


def load(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def configs_present() -> list[str]:
    return [c for c in CONFIGS if (R / c / "run-en.json").exists()]


# ------------------------------------------------------------------ score
def cmd_score(a) -> None:
    S.mkdir(parents=True, exist_ok=True)
    for c in configs_present():
        out = S / f"{c}-en.json"
        subprocess.run([sys.executable, str(ROOT / "eval/score.py"), "--run", str(R / c / "run-en.json"),
                        "--key", a.key, "--key-label", KEY_LABEL, "--out", str(out)], check=True,
                       stdout=subprocess.DEVNULL)
        print("scored", out)
        mld = R / c / "ml"
        if mld.exists() and any(mld.glob("run-*.json")):
            subprocess.run([sys.executable, str(ROOT / "eval/multilingual/score_ml.py"), "--en",
                            str(R / c / "run-en.json"), "--runs-dir", str(mld), "--key", a.key,
                            "--out-json", str(S / f"{c}-ml.json"), "--out-md", str(S / f"{c}-ml.md")], check=True)
            print("scored", S / f"{c}-ml.json")


# ------------------------------------------------------------------ metrics
def run_metrics(runs: list[dict]) -> dict:
    """Tool calls, validator rejections and estimated cost over the answers of one or more runs."""
    qs = [q for r in runs for q in r["questions"]]
    ms = [q["run_b"]["metrics"] for q in qs]
    n = len(qs)
    rew_cost = [estimate_cost(m.get("rewrite_tokens_by_model") or {})["usd"] for m in ms]
    by_model: dict[str, float] = {}
    for m in ms:
        for k, v in (m.get("est_cost_by_model") or {}).items():
            by_model[k] = by_model.get(k, 0.0) + v
    direct = [m for m in ms if m.get("direct_lookup")]
    agent = [m for m in ms if not m.get("direct_lookup")]

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    return {
        "answers": n,
        "errors": sum(bool(q["run_b"].get("error")) for q in qs),
        "error_ids": [f"{q.get('eval_language')}:{q['id']}" for q in qs if q["run_b"].get("error")],
        "tool_calls_total": sum(m["tool_calls"] for m in ms),
        "tool_calls_mean": mean([m["tool_calls"] for m in ms]),
        "tool_calls_mean_agent_answers": mean([m["tool_calls"] for m in agent]),
        "tool_calls_max": max((m["tool_calls"] for m in ms), default=None),
        "forced_final_answers": sum(bool(m.get("forced_final_answer")) for m in ms),
        "validator_rejections": sum(m["validator_rejections"] for m in ms),
        "answers_rejected": sum(1 for m in ms if m["validator_rejections"]),
        "redacted": sum(bool(m.get("redacted")) for m in ms),
        "rejection_codes": sorted({c for m in ms for errs in (m.get("validator_errors") or []) for c in errs}),
        "direct_lookups": len(direct),
        "est_cost_mean": mean([m["est_cost_usd"] for m in ms]),
        "est_cost_mean_1h_writes": mean([m["est_cost_usd_1h_cache_writes"] for m in ms]),
        "est_cost_mean_agent_answers": mean([m["est_cost_usd"] for m in agent]),
        "est_cost_mean_direct_answers": mean([m["est_cost_usd"] for m in direct]),
        "est_cost_mean_rewriting": mean(rew_cost),
        "est_cost_by_model_mean": {k: v / n for k, v in by_model.items()} if n else {},
        "tokens_mean": mean([m["total_tokens"] for m in ms]),
        "unpriced_models": sorted({u for m in ms for u in m.get("unpriced_models") or []}),
    }


def english_bar(sc: dict) -> dict:
    ov = sc["overall"]["run_b"]
    checks = {
        "grounding_failures": (sc["grounding"]["critical_failures"], sc["grounding"]["critical_failures"] == 0, "0"),
        "must_have_recall": (ov["must_have_recall"], ov["must_have_recall"] >= 0.95, ">= 95%"),
        "not_addressed": (ov["not_addressed_correct_count"], ov["not_addressed_correct_count"] == "5/5", "5/5"),
        "stored_text_mentions": (sc["stored_text_mentions"]["count"], sc["stored_text_mentions"]["count"] == 0, "0"),
    }
    return {"pass": all(ok for _, ok, _ in checks.values()),
            "checks": {k: {"value": v, "ok": ok, "bar": bar} for k, (v, ok, bar) in checks.items()},
            "failed": [k for k, (_, ok, _) in checks.items() if not ok]}


def summary() -> dict:
    out = {"date": DATE, "configs": {}, "prices_per_mtok": {m: PRICES[m] for m in ("claude-opus-5-5", "claude-haiku-5-5")}}
    for c in configs_present():
        run_en = load(R / c / "run-en.json")
        sc_en = load(S / f"{c}-en.json")
        ml_runs = [r for code in ML_CODES if (r := load(R / c / "ml" / f"run-{code}.json"))]
        sc_ml = load(S / f"{c}-ml.json")
        e = {"label": CONFIGS[c]["label"], "models": run_en["settings"]["models"], "english": {
            "metrics": run_metrics([run_en]),
            "must_have_recall": sc_en["overall"]["run_b"]["must_have_recall"] if sc_en else None,
            "citation_precision": sc_en["overall"]["run_b"]["citation_precision"] if sc_en else None,
            "failed_questions": sc_en["overall"].get("failed_questions") if sc_en else None,
            "bar": english_bar(sc_en) if sc_en else None}}
        if ml_runs:
            e["multilingual"] = {"metrics": run_metrics(ml_runs), "sets_run": len(ml_runs)}
            if sc_ml:
                langs = sc_ml["languages"]
                e["multilingual"].update({
                    "ready": sc_ml["ready"], "not_ready": sc_ml["not_ready"],
                    "per_language": {x["language"]: {k: x.get(k) for k in (
                        "ready", "reasons", "errors", "recall", "en_recall", "recall_delta", "correct_language",
                        "grounding_failures", "citation_precision")} for x in langs},
                    "min_recall_delta": min((x["recall_delta"] for x in langs if x.get("recall_delta") is not None),
                                            default=None),
                    "grounding_failures": sum(x.get("grounding_failures") or 0 for x in langs),
                    "wrong_language_answers": sum(len(x.get("wrong_language") or []) for x in langs),
                })
        out["configs"][c] = e
    return out


# ------------------------------------------------------------------ dashboard
def pct(x, d=1):
    return "—" if x is None else f"{100 * x:.{d}f}%"


def usd(x, d=4):
    return "—" if x is None else f"${x:.{d}f}"


def num(x, d=2):
    return "—" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def md_inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def md_to_html(text: str) -> str:
    """Paragraphs, '- ' lists, **bold**, *italic*, `code`. Enough for the recommendation file."""
    out, items = [], []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.strip().splitlines()
        if lines and lines[0].startswith("#"):
            out.append(f"<h3>{md_inline(lines[0].lstrip('# '))}</h3>")
            lines = lines[1:]
            if not lines:
                continue
        if all(ln.startswith("- ") or ln.startswith("  ") for ln in lines):
            for ln in lines:
                if ln.startswith("- "):
                    items.append(ln[2:])
                else:
                    items[-1] += " " + ln.strip()
            out.append("<ul>" + "".join(f"<li>{md_inline(i)}</li>" for i in items) + "</ul>")
            items = []
        else:
            out.append(f"<p>{md_inline(' '.join(ln.strip() for ln in lines))}</p>")
    return "\n".join(out)


CSS = """
:root{color-scheme:light;--bg:#f6f6f4;--surface:#fcfcfb;--surface-2:#f0efec;--border:#e2e1dc;--text:#0b0b0b;
--text-2:#52514e;--muted:#7a7974;--good:#0a7f0a;--crit:#c22f2f;--accent:#2a78d6}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){color-scheme:dark;--bg:#121211;--surface:#1a1a19;
--surface-2:#242422;--border:#33332f;--text:#f0efec;--text-2:#c3c2b7;--muted:#8f8e86;--good:#3cc43c;--crit:#e66767;--accent:#5a9ff0}}
:root[data-theme="dark"]{color-scheme:dark;--bg:#121211;--surface:#1a1a19;--surface-2:#242422;--border:#33332f;
--text:#f0efec;--text-2:#c3c2b7;--muted:#8f8e86;--good:#3cc43c;--crit:#e66767;--accent:#5a9ff0}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1180px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:22px;margin:0 0 4px} h2{font-size:16px;margin:0 0 10px} h3{font-size:14px;margin:14px 0 4px}
.sub{color:var(--text-2);margin:0 0 20px}
.note{color:var(--muted);font-size:12.5px;margin:8px 0 0}
section.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:18px;margin:0 0 18px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid var(--border);padding:7px 10px;text-align:right;vertical-align:top}
th:first-child,td:first-child{text-align:left}
thead th{background:var(--surface-2);font-weight:600;font-size:12.5px}
thead th .m{display:block;font-weight:400;color:var(--text-2);font-size:11.5px}
tr.grp td{background:var(--surface-2);font-weight:600;text-align:left;font-size:12.5px;color:var(--text-2)}
td .bar{color:var(--muted);font-size:11.5px;display:block}
.ok{color:var(--good);font-weight:600} .bad{color:var(--crit);font-weight:600}
.rec{border-left:3px solid var(--accent)}
code{background:var(--surface-2);padding:0 4px;border-radius:4px;font-size:12.5px}
"""


def dashboard(sm: dict, recommendation_md: str) -> str:
    cs = list(sm["configs"])
    cfg = sm["configs"]

    def cell(c, fn):
        try:
            return fn(cfg[c])
        except (KeyError, TypeError):
            return "—"

    def okbad(ok, text):
        return f'<span class="{"ok" if ok else "bad"}">{text}</span>'

    def bar_cell(c, key, fmt):
        b = cfg[c]["english"]["bar"]
        if not b:
            return "—"
        ch = b["checks"][key]
        return okbad(ch["ok"], fmt(ch["value"])) + f'<span class="bar">bar {html.escape(ch["bar"])}</span>'

    def ml(c, fn, missing="not run (failed English bar)"):
        m = cfg[c].get("multilingual")
        if not m:
            return f'<span class="bar">{missing}</span>'
        return fn(m)

    rows: list[tuple[str, callable]] = []
    grp = lambda t: ("__grp__", t)  # noqa: E731
    rows += [grp("English eval (50 questions)"),
             ("Passes English bar", lambda c: okbad(cfg[c]["english"]["bar"]["pass"],
                                                     "yes" if cfg[c]["english"]["bar"]["pass"] else
                                                     "no (" + ", ".join(cfg[c]["english"]["bar"]["failed"]) + ")")),
             ("Grounding failures", lambda c: bar_cell(c, "grounding_failures", str)),
             ("Must-have recall", lambda c: bar_cell(c, "must_have_recall", pct)),
             ("not_addressed", lambda c: bar_cell(c, "not_addressed", str)),
             ("Answers mentioning typos / stored text", lambda c: bar_cell(c, "stored_text_mentions", str)),
             ("Citation precision", lambda c: pct(cfg[c]["english"]["citation_precision"])),
             ("Errors", lambda c: str(cfg[c]["english"]["metrics"]["errors"])),
             ("Tool calls per answer (mean / max)", lambda c: f'{num(cfg[c]["english"]["metrics"]["tool_calls_mean"])} / '
                                                               f'{cfg[c]["english"]["metrics"]["tool_calls_max"]}'),
             ("Validator rejections (answers rejected / redacted)",
              lambda c: f'{cfg[c]["english"]["metrics"]["validator_rejections"]} '
                        f'({cfg[c]["english"]["metrics"]["answers_rejected"]} / {cfg[c]["english"]["metrics"]["redacted"]})'),
             ("Est. API cost per answer", lambda c: usd(cfg[c]["english"]["metrics"]["est_cost_mean"])),
             grp("Multilingual eval (20 questions × 9 language sets)"),
             ("Language sets ready", lambda c: ml(c, lambda m: okbad(len(m.get("ready", [])) == 9,
                                                                    f'{len(m.get("ready", []))}/9'))),
             ("Grounding failures", lambda c: ml(c, lambda m: okbad(m.get("grounding_failures") == 0,
                                                                   str(m.get("grounding_failures"))))),
             ("Answers in the wrong language", lambda c: ml(c, lambda m: okbad(m.get("wrong_language_answers") == 0,
                                                                              str(m.get("wrong_language_answers"))))),
             ("Worst recall vs English", lambda c: ml(c, lambda m: f'{100 * m["min_recall_delta"]:+.1f} pts'
                                                      if m.get("min_recall_delta") is not None else "—")),
             ("Errors", lambda c: ml(c, lambda m: str(m["metrics"]["errors"]))),
             ("Tool calls per answer (mean / max)", lambda c: ml(c, lambda m: f'{num(m["metrics"]["tool_calls_mean"])} / '
                                                                             f'{m["metrics"]["tool_calls_max"]}')),
             ("Validator rejections (answers rejected / redacted)",
              lambda c: ml(c, lambda m: f'{m["metrics"]["validator_rejections"]} '
                                        f'({m["metrics"]["answers_rejected"]} / {m["metrics"]["redacted"]})')),
             ("Est. API cost per answer", lambda c: ml(c, lambda m: usd(m["metrics"]["est_cost_mean"]))),
             ]
    head = "".join(
        f'<th>{html.escape(c)}<span class="m">agent {html.escape(cfg[c]["models"]["agent_loop"].replace("claude-", ""))}'
        f' · rewrite {html.escape(cfg[c]["models"]["query_rewriting"].replace("claude-", ""))}'
        f' · direct {html.escape(cfg[c]["models"]["direct_lookup"].replace("claude-", ""))}</span></th>' for c in cs)
    body = []
    for label, fn in rows:
        if label == "__grp__":
            body.append(f'<tr class="grp"><td colspan="{len(cs) + 1}">{html.escape(fn)}</td></tr>')
        else:
            body.append(f"<tr><td>{html.escape(label)}</td>" + "".join(f"<td>{cell(c, fn)}</td>" for c in cs) + "</tr>")
    p = sm["prices_per_mtok"]
    price_note = "; ".join(f"{m.replace('claude-', '')} ${v[0]:g} in / ${v[1]:g} out / ${v[2]:g} cache read"
                           for m, v in p.items())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gita model comparison</title><style>{CSS}</style></head>
<body><main>
<h1>Gita pipeline: model comparison</h1>
<p class="sub">{DATE} · Claude Code CLI backend only (no ANTHROPIC_API_KEY) · same prompts, tools, validator and renderer
in every configuration; only the models change.</p>
<section class="card"><h2>Configurations compared</h2><div class="scroll"><table>
<thead><tr><th></th>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>
<p class="note">Pass bars are the ones used before (VERIFICATION.md). English: grounding failures 0, must-have recall ≥ 95%,
not_addressed 5/5, no answer mentioning typos or stored text. Multilingual, per language set: 0 grounding failures, every
answer in the correct language, every question answered, recall within 10 points of the same configuration's English run.
The multilingual eval was run only for configurations that passed the English bar.</p>
<p class="note"><strong>Cost is an estimate, not a measurement:</strong> token counts per model from the CLI runs × current
Anthropic API list prices ({html.escape(price_note)}; cache writes at the 5-minute rate, 1.25× input; Haiku at its
≤100K-token prompt rate). The CLI's own time and cost figures are not reported. A validator rejection is one attempt the
validator sent back; "redacted" answers still failed after the retry and had text removed.</p>
</section>
<section class="card rec"><h2>Recommendation</h2>
{md_to_html(recommendation_md)}
</section>
</main></body></html>
"""


# ------------------------------------------------------------------ reading file
def reading_md(sm: dict) -> str:
    cs = list(sm["configs"])
    runs = {}
    for c in cs:
        runs[(c, "en")] = load(R / c / "run-en.json")
        for code in ("hi", "ta"):
            runs[(c, code)] = load(R / c / "ml" / f"run-{code}.json")

    def answer(c, lang, qid):
        r = runs.get((c, lang))
        if not r:
            return None, "*Not run: this configuration did not pass the English bar, so the multilingual eval was not run.*"
        q = next(x for x in r["questions"] if x["id"] == qid)
        rb = q["run_b"]
        if rb.get("error"):
            return q, f"*Error: {rb['error'].get('code')}*"
        return q, rb.get("answer_rendered") or ""

    def cell(text: str) -> str:
        parts = []
        for para in re.split(r"\n\s*\n", text.strip()):
            parts.append("<p>" + "<br>".join(md_inline(ln) for ln in para.splitlines()) + "</p>")
        return "".join(parts)

    out = [f"# Model comparison: life-situation answers side by side ({DATE})", "",
           "Ten life-situation answers per configuration (4 English, 3 Hindi, 3 Tamil), from the eval runs in "
           f"`eval/results/model-compare-{DATE}/`. Same question, same pipeline (CLI backend), different models:", ""]
    for c in cs:
        mo = sm["configs"][c]["models"]
        out.append(f"- **{c}**: agent loop `{mo['agent_loop']}`, query rewriting `{mo['query_rewriting']}`, "
                   f"direct lookup `{mo['direct_lookup']}`")
    out += ["", "Answers are shown as the user reads them: text blocks as written, each verse card as **[verse ID]** "
            "followed by the agent's one-line meaning. The card itself (Sanskrit, transliteration, Besant's translation) "
            "comes from the database and is the same in every configuration. Under each answer: the verses cited, tool "
            "calls, validator rejections and the estimated API cost of that answer.", ""]
    for i, (lang, qid) in enumerate(READING, 1):
        q0 = next((q for c in cs if (q := answer(c, lang, qid)[0])), None)
        question = q0["question"] if q0 else qid
        out += [f"## {i}. {LANG_NAME[lang]} · {qid}", "", f"> {question}", ""]
        out.append("<table>\n<tr>" + "".join(f'<th width="{100 // len(cs)}%">{c}</th>' for c in cs) + "</tr>\n<tr>")
        for c in cs:
            q, text = answer(c, lang, qid)
            meta = ""
            if q and not q["run_b"].get("error"):
                m = q["run_b"]["metrics"]
                meta = (f"<p><sub>cited: {', '.join(q['run_b'].get('cited_ids') or []) or '—'} · tool calls: "
                        f"{m['tool_calls']} · validator rejections: {m['validator_rejections']} · est. cost: "
                        f"${m['est_cost_usd']:.4f}</sub></p>")
            out.append(f'<td valign="top">\n\n{cell(text)}{meta}\n\n</td>')
        out += ["</tr>\n</table>", ""]
    return "\n".join(out) + "\n"


def cmd_report(a) -> None:
    sm = summary()
    S.mkdir(parents=True, exist_ok=True)
    (S / "summary.json").write_text(json.dumps(sm, indent=1, ensure_ascii=False))
    rec = Path(a.recommendation).read_text() if a.recommendation else "(no recommendation yet)"
    DASH.write_text(dashboard(sm, rec))
    MD.write_text(reading_md(sm))
    print("wrote", S / "summary.json", DASH, MD)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("--key", required=True, help="answer key (git show origin/eval-key:eval/answer_key.json); never commit")
    r = sub.add_parser("report")
    r.add_argument("--recommendation", help="markdown file with the recommendation text")
    a = ap.parse_args(argv)
    {"score": cmd_score, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
