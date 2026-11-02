#!/usr/bin/env python3
"""Multilingual scoring: each language's run on the 20 selected questions vs the English run.

    python3 eval/multilingual/score_ml.py --en eval/results/api-en.json \
        --runs-dir eval/results/ml --out-json eval/scores/ml/scores-ml.json --out-md eval/scores/ml/scores-ml.md
    # or name runs one by one:  --run ta=eval/results/ml/run-ta.json --run hi-Latn=eval/results/ml/run-hi-Latn.json

The answer key is read at run time from `git show origin/eval-key:eval/answer_key.json` (or --key
PATH); it is never written anywhere by this script except as recall numbers.

Per language (eval codes hi, hi-Latn, ta, te, kn, ml, mr, bn, gu):
  recall      must_have recall of the cited verses (eval/score.py's score(), same extraction),
              on the selected ids, compared with the English run's recall on the same ids.
  language    every answer's prose (text blocks; placeholders, verse ids, quotes, IAST and Latin
              proper names ignored) is detected as the expected language (langdetect.py); no text
              block (>= 30 letters) and no meaning line is detected as another language; the
              Answer's `language` and each card's `meaning_language` equal the profile language.
  grounding   eval/score.py grounding failures (ids, quotes, placeholders, verse text in prose)
              + card-level: every verse card's sanskrit / iast / translation / translator / speaker
              / addressee equal the stored record in data/gita.sqlite exactly, chapter/verse match
              the id, and user_script equals indic_transliteration of the stored Devanagari into
              the language's scheme (src/pipeline/interface.py USER_SCRIPT), or null where none
              + verse text written into the prose in the user's script (any 4 consecutive words
              of a verse's stored Devanagari or its user-script transliteration).
Pass bar (per language): grounding failures 0, every answer in the correct language, every selected
question answered, recall >= English recall - 10 points. Languages that fail are listed as NOT READY.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import langdetect

GITA_DB = ROOT / "data" / "gita.sqlite"
SELECTION = HERE / "selection.json"
ML_LANGUAGES = ("hi", "hi-Latn", "ta", "te", "kn", "ml", "mr", "bn", "gu")
API_LANGUAGE = {"hi-Latn": "hi"}
# Copied from src/pipeline/interface.py USER_SCRIPT (checked equal in tests).
USER_SCRIPT = {"en": None, "hi": None, "mr": None, "ta": "tamil", "te": "telugu", "kn": "kannada",
               "ml": "malayalam", "bn": "bengali", "gu": "gujarati"}
CARD_FIELDS = {"sanskrit": "sanskrit", "iast": "transliteration", "translation": "translation",
               "translator": "translator", "speaker": "speaker", "addressee": "addressee"}
RECALL_MARGIN = 0.10
BLOCK_MIN_LETTERS = 30
NGRAM = 4


def api_language(code: str) -> str:
    return API_LANGUAGE.get(code, code)


# ------------------------------------------------------------------ inputs
def load_score_module():
    spec = importlib.util.spec_from_file_location("gita_eval_score", ROOT / "eval" / "score.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_key(path: str | None = None) -> list[dict]:
    if path:
        return json.loads(Path(path).read_text())
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "show", "origin/eval-key:eval/answer_key.json"],
                             capture_output=True, text=True, check=True, timeout=60)
    except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired) as e:
        detail = getattr(e, "stderr", "") or str(e)
        raise RuntimeError("cannot read the answer key with `git show origin/eval-key:eval/answer_key.json` "
                           f"(run `git fetch origin eval-key`, or pass --key PATH): {detail.strip()}") from e
    return json.loads(out.stdout)


def load_verses(db: Path = GITA_DB) -> dict[str, dict]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return {r["id"]: dict(r) for r in con.execute("SELECT * FROM verses")}
    finally:
        con.close()


def load_selection() -> list[str]:
    return json.loads(SELECTION.read_text())["ids"]


# ------------------------------------------------------------------ transliteration
_TRANSLIT_CACHE: dict = {}


def user_script_text(devanagari: str, scheme: str) -> str:
    from indic_transliteration import sanscript
    return sanscript.transliterate(devanagari, sanscript.DEVANAGARI, scheme)


def script_ngrams(verses: dict, scheme: str | None) -> dict:
    """4-word shingles of every verse's Devanagari and (if any) user-script text -> verse ids."""
    if scheme in _TRANSLIT_CACHE:
        return _TRANSLIT_CACHE[scheme]
    idx: dict = {}
    for vid, v in verses.items():
        texts = [v["sanskrit"]] + ([user_script_text(v["sanskrit"], scheme)] if scheme else [])
        for t in texts:
            ws = [w for w in re.split(r"[\s|।॥]+", t) if w]
            for i in range(len(ws) - NGRAM + 1):
                idx.setdefault(tuple(ws[i:i + NGRAM]), set()).add(vid)
    _TRANSLIT_CACHE[scheme] = idx
    return idx


def verse_text_in_script(prose: str, idx: dict) -> list[dict]:
    ws = [w.strip(".,;:!?\"'“”()*_") for w in re.split(r"[\s|।॥]+", prose)]
    ws = [w for w in ws if w]
    hits, i = [], 0
    while i <= len(ws) - NGRAM:
        key = tuple(ws[i:i + NGRAM])
        if key in idx:
            hits.append({"text": " ".join(key), "verses": sorted(idx[key])})
            i += NGRAM
        else:
            i += 1
    return hits


# ------------------------------------------------------------------ checks
def card_failures(card: dict, verses: dict, lang: str) -> list[dict]:
    vid = card.get("id")
    v = verses.get(vid)
    if not v:
        return [{"check": "card_id_exists", "verse": vid, "detail": f"verse card {vid} is not in data/gita.sqlite"}]
    out = []
    if card.get("chapter") != v["chapter"] or card.get("verse") != v["verse"]:
        out.append({"check": "card_chapter_verse", "verse": vid,
                    "detail": f"chapter/verse {card.get('chapter')}.{card.get('verse')} do not match the id"})
    for cf, dbf in CARD_FIELDS.items():
        if card.get(cf) != v[dbf]:
            out.append({"check": f"card_{cf}", "verse": vid, "card": card.get(cf), "stored": v[dbf],
                        "detail": f"card {cf} differs from the stored {dbf} of {vid}"})
    scheme = USER_SCRIPT.get(lang)
    us = card.get("user_script")
    if scheme is None:
        if us is not None:
            out.append({"check": "card_user_script", "verse": vid, "card": us,
                        "detail": f"user_script must be null for language {lang}"})
    else:
        want = {"script": scheme, "text": user_script_text(v["sanskrit"], scheme)}
        if us != want:
            out.append({"check": "card_user_script", "verse": vid, "card": us, "stored": want,
                        "detail": f"user_script is not the {scheme} transliteration of the stored Devanagari"})
    return out


def answer_prose(rb: dict) -> tuple[str, list[str], list[dict]]:
    """(all prose, text block markdowns, verse cards). Falls back to the placeholder answer."""
    blocks = rb.get("blocks")
    if blocks:
        texts = [b.get("markdown") or "" for b in blocks if b.get("type") == "text"]
        cards = [b.get("card") or {} for b in blocks if b.get("type") == "verse"]
        return "\n\n".join(texts), texts, cards
    ans = rb.get("answer") or ""
    return ans, [ans] if ans else [], []


def language_check(rb: dict, expected: str) -> dict:
    prose, texts, cards = answer_prose(rb)
    api_lang = api_language(expected)
    problems = []
    if rb.get("error") or not prose.strip():
        problems.append("no answer" + (f" ({rb['error'].get('code')})" if rb.get("error") else ""))
        return {"ok": False, "detected": None, "problems": problems}
    det = langdetect.detect(prose)
    if det != expected:
        problems.append(f"answer prose detected as {det}, expected {expected}")
    for i, t in enumerate(texts):
        clean = langdetect.prose_for_detection(t)
        if langdetect.dominant_script(clean)[2] >= BLOCK_MIN_LETTERS:
            d = langdetect.detect(t)
            if d is not None and d != expected:
                problems.append(f"text block {i} detected as {d}")
    for c in cards:
        m = c.get("meaning")
        if m:
            d = langdetect.detect(m)
            if d is not None and d != expected:
                problems.append(f"meaning of {c.get('id')} detected as {d}")
            if c.get("meaning_language") != api_lang:
                problems.append(f"meaning_language of {c.get('id')} is {c.get('meaning_language')}, expected {api_lang}")
    if rb.get("answer_language") is not None and rb["answer_language"] != api_lang:
        problems.append(f"answer.language is {rb['answer_language']}, expected {api_lang}")
    return {"ok": not problems, "detected": det, "problems": problems}


# ------------------------------------------------------------------ scoring
def subset_run(run: dict, ids: list[str]) -> tuple[dict, list[str]]:
    by_id = {}
    for q in run.get("questions", []):
        qid = q.get("base_id") or q["id"]
        by_id.setdefault(qid, dict(q, id=qid))
    qs = [by_id[i] for i in ids if i in by_id]
    for q in qs:
        q["run_a"] = dict(q.get("run_a") or {})
        q["run_a"].setdefault("top10", [])  # score.py needs one; Run A is not judged here
    return dict(run, questions=qs), [i for i in ids if i not in by_id]


def score_subset(run: dict, key: list[dict], verses: dict, ids: list[str], scorer=None) -> tuple[dict, list[str]]:
    scorer = scorer or load_score_module()
    sub, missing = subset_run(run, ids)
    keymap = {k["id"]: k for k in key}
    gita = [{"id": v["id"], "sanskrit": v["sanskrit"], "transliteration": v["transliteration"],
             "translation": v["translation"]} for v in verses.values()]
    present = [q for q in sub["questions"] if q["id"] in keymap]
    missing += [q["id"] for q in sub["questions"] if q["id"] not in keymap]
    res = scorer.score(dict(sub, questions=present), [keymap[q["id"]] for q in present], gita, "auto")
    return res, missing


def recall_on(sc: dict, missing: list[str]) -> float | None:
    """Mean must_have recall; a selected question with no result counts as 0."""
    vals = [q["run_b"]["must_have_recall"] for q in sc["questions"] if q["run_b"]["must_have_recall"] is not None]
    vals += [0.0] * len(missing)
    return round(sum(vals) / len(vals), 4) if vals else None



# ------------------------------------------------------------------ Devanagari prose (hi, mr)
DEVANAGARI_PROSE = ("hi", "mr")
_DEVA_RE = re.compile("[\u0900-\u097F]")
_SKT_INDEX = None


def _sanskrit_index():
    global _SKT_INDEX
    if _SKT_INDEX is None:
        sys.path.insert(0, str(ROOT / "src"))
        from render import default_store
        from validator.indic import sanskrit_index
        _SKT_INDEX = sanskrit_index(default_store())
    return _SKT_INDEX


def _deva_bigrams(text: str) -> set[tuple[str, str]]:
    toks = re.findall("[\u0900-\u0963\u0966-\u097F]+", text)
    return set(zip(toks, toks[1:], strict=False))


def is_hindi_prose_false_positive(failure: dict, verses: dict) -> bool:
    """eval/score.py treats every Devanagari span as quoted Sanskrit. In a Hindi/Marathi answer the
    prose itself is Devanagari, so a flagged span is reclassified as prose only when BOTH
    independent checks find no verse text in it: (1) no two consecutive words of the span occur as
    two consecutive words of any stored Sanskrit verse, (2) the validator's Sanskrit n-gram index
    (strict Devanagari + transliterations) finds no run of verse words. Reclassified spans stay
    listed in the report."""
    q = failure.get("quoted") or ""
    if failure.get("check") not in ("sanskrit_exact", "verse_text_outside_placeholder") or not _DEVA_RE.search(q):
        return False
    stored = set()
    for v in verses.values():
        stored |= _deva_bigrams(v["sanskrit"])
    if _deva_bigrams(q) & stored:
        return False
    return not _sanskrit_index().find(q)


def score_language(code: str, run: dict | None, en_recall: float | None, key: list[dict], verses: dict,
                   ids: list[str], scorer=None) -> dict:
    if run is None:
        return {"language": code, "ready": False, "reasons": ["no results file for this language"],
                "n": 0, "recall": None, "en_recall": en_recall}
    sc, missing = score_subset(run, key, verses, ids, scorer)
    api_lang = api_language(code)
    reclassified: list[dict] = []
    if api_lang in DEVANAGARI_PROSE:
        kept = []
        for f in sc["grounding"]["failures"]:
            (reclassified if is_hindi_prose_false_positive(f, verses) else kept).append(f)
        sc["grounding"]["failures"] = kept
        sc["grounding"]["critical_failures"] = sum(f.get("severity") == "CRITICAL" for f in kept)
        gone = {(f.get("qid"), f.get("quoted")) for f in reclassified}
        for sq in sc["questions"]:
            sq["grounding"]["failures"] = len([f for f in kept if f.get("qid") == sq["id"]]) \
                if any(q == sq["id"] for q, _ in gone) else sq["grounding"]["failures"]
    idx = script_ngrams(verses, USER_SCRIPT.get(api_lang))
    per_q, card_fails, script_fails, lang_bad = [], [], [], []
    by_id = {q["id"]: q for q in subset_run(run, ids)[0]["questions"]}
    for sq in sc["questions"]:
        rq = by_id[sq["id"]]
        rb = rq["run_b"]
        expected = rq.get("eval_language") or code
        if expected != code:
            lang_bad.append(sq["id"])
        lc = language_check(rb, code)
        prose, _, cards = answer_prose(rb)
        cf = [dict(f, qid=sq["id"]) for c in cards for f in card_failures(c, verses, api_lang)]
        sf = ([dict(h, qid=sq["id"], check="verse_text_in_user_script") for h in verse_text_in_script(
            langdetect.PLACEHOLDER_RE.sub(" ", prose), idx)])
        card_fails += cf
        script_fails += sf
        per_q.append({"id": sq["id"], "type": sq["type"], "must_have_recall": sq["run_b"]["must_have_recall"],
                      "missing_must_have": sq["run_b"]["missing_must_have"],
                      "citation_precision": sq["run_b"]["citation_precision"],
                      "not_addressed_correct": sq["run_b"]["not_addressed_correct"],
                      "grounding_failures_score_py": sq["grounding"]["failures"],
                      "card_failures": len(cf), "user_script_text_failures": len(sf), "cards": len(cards),
                      "language": lc, "error": (rb.get("error") or {}).get("code"),
                      "seconds": (rb.get("metrics") or {}).get("seconds"),
                      "cost_usd": (rb.get("metrics") or {}).get("cost_usd")})
    recall = recall_on(sc, missing)
    g_score = sc["grounding"]["critical_failures"]
    g_total = g_score + len(card_fails) + len(script_fails)
    wrong_lang = [q["id"] for q in per_q if not q["language"]["ok"]]
    reasons = []
    if missing:
        reasons.append(f"{len(missing)} selected question(s) without a result: {', '.join(missing)}")
    if g_total:
        reasons.append(f"grounding failures: {g_total} (score.py {g_score}, cards {len(card_fails)}, "
                       f"verse text in user script {len(script_fails)})")
    if wrong_lang:
        reasons.append(f"{len(wrong_lang)} answer(s) not in {code}: {', '.join(wrong_lang)}")
    if recall is None or en_recall is None:
        reasons.append("recall not computable")
    elif recall < en_recall - RECALL_MARGIN - 1e-9:
        reasons.append(f"recall {recall:.1%} is more than {RECALL_MARGIN:.0%} below English {en_recall:.1%}")
    if lang_bad:
        reasons.append(f"results file has eval_language other than {code} for: {', '.join(lang_bad)}")

    def avg(xs):
        xs = [x for x in xs if isinstance(x, (int, float))]
        return round(sum(xs) / len(xs), 4) if xs else None
    na = [q for q in per_q if q["not_addressed_correct"] is not None]
    return {
        "language": code, "api_language": api_lang, "ready": not reasons, "reasons": reasons,
        "n": len(per_q), "missing": missing, "errors": sum(bool(q["error"]) for q in per_q),
        "recall": recall, "en_recall": en_recall,
        "recall_delta": round(recall - en_recall, 4) if recall is not None and en_recall is not None else None,
        "citation_precision": sc["overall"]["run_b"]["citation_precision"],
        # score.py's not_addressed check is an English regex; informational only for other languages
        "not_addressed_correct": f"{sum(bool(q['not_addressed_correct']) for q in na)}/{len(na)}",
        "not_addressed_note": "eval/score.py's not_addressed check matches English wording only; "
                              "not meaningful for this language and not part of the pass bar",
        "correct_language": f"{len(per_q) - len(wrong_lang)}/{len(per_q) + len(missing)}",
        "wrong_language": wrong_lang,
        "grounding_failures": g_total, "grounding_failures_score_py": g_score,
        "card_failures": len(card_fails), "user_script_text_failures": len(script_fails),
        "cards_checked": sum(q["cards"] for q in per_q),
        "avg_seconds": avg(q["seconds"] for q in per_q), "avg_cost_usd": avg(q["cost_usd"] for q in per_q),
        "failures": {"score_py": sc["grounding"]["failures"], "cards": card_fails, "user_script_text": script_fails},
        "reclassified_as_prose": reclassified,
        "questions": per_q,
    }


def score_all(en_run: dict, runs: dict[str, dict], key: list[dict], verses: dict | None = None,
              ids: list[str] | None = None) -> dict:
    verses = verses or load_verses()
    ids = ids or load_selection()
    scorer = load_score_module()
    en_sc, en_missing = score_subset(en_run, key, verses, ids, scorer)
    en_recall = recall_on(en_sc, en_missing)
    langs = [score_language(code, runs.get(code), en_recall, key, verses, ids, scorer) for code in ML_LANGUAGES]
    extra = sorted(set(runs) - set(ML_LANGUAGES))
    return {
        "selection": ids,
        "english": {"recall": en_recall, "missing": en_missing, "n": len(en_sc["questions"]),
                    "grounding_failures_score_py": en_sc["grounding"]["critical_failures"],
                    "citation_precision": en_sc["overall"]["run_b"]["citation_precision"],
                    "run_id": en_run.get("run_id")},
        "pass_bar": {"grounding_failures": 0, "correct_language": "every answer",
                     "recall_margin_vs_english": RECALL_MARGIN},
        "languages": langs,
        "ready": [x["language"] for x in langs if x["ready"]],
        "not_ready": [x["language"] for x in langs if not x["ready"]],
        "ignored_runs": extra,
    }


def pct(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def markdown(res: dict) -> str:
    en = res["english"]
    lines = [
        "# Multilingual eval",
        "",
        f"Selected questions: {len(res['selection'])} ({', '.join(res['selection'])}).",
        f"English baseline ({en.get('run_id') or 'English run'}): must_have recall {pct(en['recall'])} on these ids"
        + (f"; missing: {', '.join(en['missing'])}" if en["missing"] else "") + ".",
        "",
        "Pass bar: grounding failures 0, every answer in the correct language, recall within 10 points of English.",
        ("Recall = must_have recall of the cited verses on the selected ids (questions with an empty must_have "
         "do not count). eval/score.py's not_addressed framing check matches English wording "
         "only, so it is left out here (it is in the JSON for reference)."),
        "",
        ("| Language | Status | Answers | Errors | Correct language | Grounding failures (score.py / cards / script) "
         "| Recall | vs English | Avg time | Avg cost |"),
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for x in res["languages"]:
        status = "ready" if x["ready"] else "**NOT READY**"
        if x["n"] == 0 and not x.get("missing"):
            lines.append(f"| {x['language']} | {status} | 0 | - | - | - | - | - | - | - |")
            continue
        g = f"{x['grounding_failures']} ({x['grounding_failures_score_py']} / {x['card_failures']} / " \
            f"{x['user_script_text_failures']})"
        delta = "n/a" if x["recall_delta"] is None else f"{x['recall_delta'] * 100:+.1f} pts"
        t = "n/a" if x["avg_seconds"] is None else f"{x['avg_seconds']:.1f} s"
        c = "n/a" if x["avg_cost_usd"] is None else f"${x['avg_cost_usd']:.3f}"
        lines.append(f"| {x['language']} | {status} | {x['n']} | {x['errors']} | {x['correct_language']} | {g} | "
                     f"{pct(x['recall'])} | {delta} | {t} | {c} |")
    lines += ["", f"Ready: {', '.join(res['ready']) or 'none'}.",
              f"Not ready: {', '.join(res['not_ready']) or 'none'}.", ""]
    for x in res["languages"]:
        if not x["ready"]:
            lines.append(f"- **{x['language']}**: " + "; ".join(x["reasons"]))
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Score multilingual runs against the English run.")
    ap.add_argument("--en", required=True, help="English results file (eval/score.py format), e.g. the API run")
    ap.add_argument("--run", action="append", default=[], metavar="CODE=PATH", help="a language's results file")
    ap.add_argument("--runs-dir", help="directory with run-<code>.json files (hi, hi-Latn, ta, …)")
    ap.add_argument("--key", help="answer key file (default: git show origin/eval-key:eval/answer_key.json)")
    ap.add_argument("--ids", help="comma-separated question ids (default: selection.json)")
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-md", required=True)
    a = ap.parse_args(argv)
    paths: dict[str, Path] = {}
    if a.runs_dir:
        for code in ML_LANGUAGES:
            p = Path(a.runs_dir) / f"run-{code}.json"
            if p.exists():
                paths[code] = p
    for spec in a.run:
        code, _, path = spec.partition("=")
        if not path:
            ap.error(f"--run needs CODE=PATH, got {spec}")
        paths[code] = Path(path)
    runs = {code: json.loads(p.read_text()) for code, p in paths.items()}
    key = load_key(a.key)
    res = score_all(json.loads(Path(a.en).read_text()), runs, key, ids=a.ids.split(",") if a.ids else None)
    res["inputs"] = {"en": a.en, "runs": {c: str(p) for c, p in paths.items()},
                     "answer_key": a.key or "origin/eval-key:eval/answer_key.json"}
    for p, text in ((a.out_json, json.dumps(res, indent=2, ensure_ascii=False) + "\n"), (a.out_md, markdown(res))):
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        Path(p).write_text(text)
    print(markdown(res))
    return 0 if not res["not_ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
