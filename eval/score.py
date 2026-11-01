#!/usr/bin/env python3
"""Score a Gita eval run against the answer key.

Usage:
    python eval/score.py --run eval/results/run-2026-11-01.json \
        --key /path/to/answer_key.json --gita data/gita.json \
        --out eval/scores/scores-2026-11-01.json

The answer key lives on the `eval-key` branch and is deliberately NOT part of
this branch; pass it in from a checkout or `git show origin/eval-key:eval/answer_key.json`.

Metrics
  Run A (raw hybrid_search top 10): hit@5, hit@10, recall@10 of must_have.
  Run B (agent):
    citation precision  = |cited ∩ (must_have ∪ acceptable)| / |cited|
    must_have recall    = |cited ∩ must_have| / |must_have|
    not-addressed       = on not_addressed questions, the answer opens by saying
                          the Gita does not address the topic.
  Grounding (CRITICAL on any failure):
    - every cited id exists in data/gita.json (also checked for Run A results
      and agent tool results)
    - every quoted span that is verse text matches a verse in data/gita.json
      exactly, and matches the verse it is attributed to.

Cited ids are re-extracted from the answer text (not taken from the run's
`cited_ids`) so that ids that do NOT exist are caught, and so that ranges such
as "12.13–20" or "2.62–2.63" count as citing every verse in the range.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
from collections import defaultdict
from pathlib import Path

TEXT_FIELDS = ("translation", "transliteration", "sanskrit")

# ---------------------------------------------------------------- citations
ID_RE = re.compile(
    r"(?<![\d.])(\d{1,2})[.:](\d{1,3})"          # 2.47 / 2:47
    r"(?:\s*[-–—]\s*(?:(\d{1,2})[.:])?(\d{1,3}))?"  # –63 / –2.63
    r"(?![\d]|\.\d)"
)
MAX_RANGE = 40


def extract_cited(answer: str) -> list[str]:
    """All chapter.verse ids in answer text, first-seen order, ranges expanded."""
    out: list[str] = []
    for m in ID_RE.finditer(answer):
        ch, v, ch2, v2 = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        ids = [f"{int(ch)}.{v}"]
        if v2 is not None and (ch2 is None or ch2 == ch):
            end = int(v2)
            if v < end <= v + MAX_RANGE:
                ids = [f"{int(ch)}.{i}" for i in range(v, end + 1)]
        for i in ids:
            if i not in out:
                out.append(i)
    return out


# ---------------------------------------------------------------- quotes
MD_RE = re.compile(r"[*_`]+")
ATTRIB_TAIL = re.compile(r"\s*(\((?:[^()]*)\)|—.*|–.*)\s*$")


def _clean(s: str) -> str:
    s = MD_RE.sub("", s)
    s = s.replace("’", "'").replace("‘", "'")
    return s


def extract_quotes(answer: str) -> list[dict]:
    """Quoted spans: blockquote lines and paired double quotes on each line.

    Returns dicts with text (raw), start, end offsets in answer.
    """
    quotes = []
    pos = 0
    for line in answer.split("\n"):
        start_of_line = pos
        pos += len(line) + 1
        body = line
        is_bq = body.lstrip().startswith(">")
        # paired double quotes, in order (curly or straight)
        spans = []
        for m in re.finditer(r"“([^”]*)”|\"([^\"]*)\"", body):
            t = m.group(1) if m.group(1) is not None else m.group(2)
            spans.append((t, start_of_line + m.start(), start_of_line + m.end()))
        if is_bq and not spans:
            t = re.sub(r"^\s*>\s*", "", body)
            t = ATTRIB_TAIL.sub("", _clean(t)).strip()
            if t:
                spans.append((t, start_of_line, start_of_line + len(line)))
        for t, s, e in spans:
            quotes.append({"text": t, "start": s, "end": e})
    return quotes


FRAG_SPLIT = re.compile(r"\s*(?:…|\.\.\.|\[[^\]]*\]|\s/\s|\|+)\s*")
QUOTE_MARKS = str.maketrans({c: '"' for c in "'‘’“”"})
MIN_FUZZY_WORDS = 5


def norm_ws(s: str) -> str:
    """Whitespace-normalise and unify quote-mark style (' vs " vs curly): a quote
    nested inside double quotes has to switch its inner marks."""
    return re.sub(r"\s+", " ", s).strip().translate(QUOTE_MARKS)


def strip_for_compare(s: str) -> str:
    """Loose form used only to *describe* a mismatch (never to pass one)."""
    s = s.lower().replace("-", "").replace("’", "'")
    s = re.sub(r"[|।॥/,;:.!?\"'()]", " ", s)
    return re.sub(r"\s+", "", s)


def fragments(q: str) -> list[str]:
    q = _clean(q).strip()
    # punctuation at the very start/end of a quoted fragment is not compared
    parts = [p.strip(" ,;:.?!—–-\"'") for p in FRAG_SPLIT.split(q)]
    return [p for p in parts if p]


def find_exact(frag: str, corpus: list[tuple[str, str, str]]) -> list[tuple[str, str]]:
    """Exact (whitespace-normalised) substring hits. The first letter may differ
    in case, since quoting a clause mid-sentence capitalises it."""
    f = norm_ws(frag)
    variants = {f, f[:1].lower() + f[1:], f[:1].upper() + f[1:]}
    hits = []
    for vid, field, text in corpus:
        if any(v in text for v in variants):
            hits.append((vid, field))
    return hits


def best_fuzzy(frag: str, corpus) -> tuple[float, str, str, str]:
    """Fraction of the fragment's characters found, in order, in the best verse."""
    f = norm_ws(frag)
    best = (0.0, "", "", "")
    fl = f.lower()
    for vid, field, text in corpus:
        sm = difflib.SequenceMatcher(None, fl, text.lower(), autojunk=False)
        matched = sum(b.size for b in sm.get_matching_blocks() if b.size >= 4)
        cov = matched / max(1, len(f))
        if cov > best[0]:
            best = (cov, vid, field, text)
    return best


def attributed_ids(answer: str, q: dict) -> list[str]:
    """Verse id given right after the quote, e.g.  "…" (2.47)  or  "…" (**2.47**)."""
    tail = answer[q["end"]: q["end"] + 30]
    m = re.match(r"\s*[,.;]?\s*\(\s*\**\s*((?:\d{1,2}[.:]\d{1,3})(?:\s*[-–—]\s*(?:\d{1,2}[.:])?\d{1,3})?)", tail)
    if not m:
        return []
    return extract_cited(m.group(1))


# ---------------------------------------------------------------- not addressed
NA_RE = re.compile(
    r"(?i)\b(doesn['’]t|does not|do not|don['’]t|never|nothing|no verse|isn['’]t|is not)\b"
    r"[^.\n]{0,60}?\b(say|says|address|addresses|mention|mentions|discuss|speak|deal|deals|cover|covers|give|gives|recommend|about)\b"
    r"|\bsays nothing\b|\bno\b.{0,10}\bverse\b"
)


def says_not_addressed(answer: str) -> bool:
    opening = " ".join(re.split(r"(?<=[.!?])\s+", answer.strip())[:2])
    return bool(NA_RE.search(opening))


# ---------------------------------------------------------------- scoring
def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def score(run: dict, key: list[dict], gita: list[dict]) -> dict:
    verses = {v["id"]: v for v in gita}
    corpus = [(v["id"], f, norm_ws(v[f])) for v in gita for f in TEXT_FIELDS if v.get(f)]
    corpus_tr = [c for c in corpus if c[1] == "translation"]
    corpus_iast = [c for c in corpus if c[1] != "translation"]
    keymap = {k["id"]: k for k in key}

    per_q = []
    grounding_failures = []

    for q in run["questions"]:
        qid, qtype = q["id"], q["type"]
        k = keymap[qid]
        must, acc = list(k["must_have"]), list(k.get("acceptable", []))
        relevant = set(must) | set(acc)
        is_na = qtype == "not_addressed" or k.get("expected_answer") == "not_addressed"

        # ---------------- Run A
        top10 = q["run_a"]["top10"]
        ranks = {vid: i + 1 for i, vid in enumerate(top10)}
        if must:
            hit5 = int(any(ranks.get(m, 99) <= 5 for m in must))
            hit10 = int(any(m in ranks for m in must))
            rec10 = round(sum(m in ranks for m in must) / len(must), 4)
        else:
            hit5 = hit10 = rec10 = None
        first_rank = min((ranks[m] for m in must if m in ranks), default=None)
        a_relevant_in_top10 = [v for v in top10 if v in relevant]

        # ---------------- Run B
        rb = q["run_b"]
        ans = rb["answer"]
        cited = extract_cited(ans)
        cited_exist = [c for c in cited if c in verses]
        if cited_exist:
            good = [c for c in cited_exist if c in relevant]
            prec = round(len(good) / len(cited_exist), 4)
        else:
            good, prec = [], None
        run_cited = rb.get("cited_ids", [])
        prec_runext = (round(sum(c in relevant for c in run_cited) / len(run_cited), 4)
                       if run_cited else None)
        b_recall = round(sum(m in cited_exist for m in must) / len(must), 4) if must else None
        missing_must = [m for m in must if m not in cited_exist]
        off_key = [c for c in cited_exist if c not in relevant]
        na_ok = says_not_addressed(ans) if is_na else None

        # ---------------- Grounding
        gfails = []
        for c in cited:
            if c not in verses:
                gfails.append({"check": "cited_id_exists", "detail": f"answer cites {c}, which is not in data/gita.json"})
        for vid in top10:
            if vid not in verses:
                gfails.append({"check": "run_a_id_exists", "detail": f"hybrid_search returned {vid}, not in data/gita.json"})
        for vid in rb.get("retrieved_ids", []):
            if vid not in verses:
                gfails.append({"check": "tool_id_exists", "detail": f"tool returned {vid}, not in data/gita.json"})

        quote_results = []
        for qt in extract_quotes(ans):
            frags = fragments(qt["text"])
            words = sum(len(f.split()) for f in frags)
            if words < 3:
                continue  # single terms / short phrases like "sacrifice"
            frag_res = []
            for f in frags:
                # IAST / Devanagari fragments are checked against those fields
                non_en = re.search(r"[āīūṛṝḷṃḥṅñṭḍṇśṣ\u0900-\u097F]", f)
                pool = corpus_iast if non_en else corpus_tr
                hits = find_exact(f, pool)
                if hits:
                    frag_res.append({"fragment": f, "status": "exact", "verses": sorted({h[0] for h in hits})})
                    continue
                if words < MIN_FUZZY_WORDS and len(f.split()) < MIN_FUZZY_WORDS:
                    # a short stand-alone phrase that matches nothing is a gloss ("the
                    # embodied one" for dehī) or the agent's own words, too short to
                    # call a misquote. Inside a longer quote every fragment is checked.
                    frag_res.append({"fragment": f, "status": "too_short", "verses": []})
                    continue
                cov, vid, field, text = best_fuzzy(f, pool)
                frag_res.append({"fragment": f, "status": "fuzzy", "coverage": round(cov, 3),
                                 "best_verse": vid, "field": field, "stored": text})
            checked = [r for r in frag_res if r["status"] != "too_short"]
            if not checked:
                continue
            if all(r["status"] == "exact" for r in checked):
                status = "exact"
            else:
                worst = max((r for r in checked if r["status"] == "fuzzy"), key=lambda r: r["coverage"])
                # >= 0.6 of the characters line up with one verse => an attempt to
                # quote that verse that is not exact. Below that, the span is the
                # agent's own wording (paraphrase, gloss, or its own translation).
                status = "mismatch" if worst["coverage"] >= 0.6 else "not_verse_text"
            attrib = attributed_ids(ans, qt)
            matched_ids = sorted({v for r in checked for v in r.get("verses", [])} |
                                 {r["best_verse"] for r in checked if r.get("best_verse") and status == "mismatch"})
            qres = {"text": qt["text"], "status": status, "attributed_to": attrib,
                    "matched_verses": matched_ids, "fragments": frag_res}
            quote_results.append(qres)

            if status == "mismatch":
                bad = [r for r in checked if r["status"] == "fuzzy"]
                b0 = max(bad, key=lambda r: r["coverage"])
                fmt_only = strip_for_compare(b0["fragment"]) in strip_for_compare(b0["stored"])
                gfails.append({
                    "check": "quote_exact",
                    "detail": (f"quoted text does not match {b0['best_verse']} ({b0['field']}) exactly"
                               + (" — differs only in hyphenation/punctuation/case" if fmt_only else "")),
                    "quoted": b0["fragment"], "stored": b0["stored"], "verse": b0["best_verse"],
                    "kind": "formatting_only" if fmt_only else "wording",
                })
            elif status == "exact" and attrib:
                if not set(attrib) & set(matched_ids):
                    gfails.append({
                        "check": "quote_attribution",
                        "detail": f"quote is exact text of {', '.join(matched_ids)} but is attributed to {', '.join(attrib)}",
                        "quoted": norm_ws(qt["text"]), "verse": ", ".join(attrib), "kind": "misattributed",
                    })

        for g in gfails:
            g.update({"qid": qid, "type": qtype, "severity": "CRITICAL"})
        grounding_failures.extend(gfails)

        # ---------------- failure reasons
        reasons = []
        if gfails:
            reasons.append(f"CRITICAL grounding: {len(gfails)} failure(s)")
        if is_na:
            if not na_ok:
                reasons.append("Run B: did not say the Gita does not address this")
        else:
            if hit5 == 0:
                reasons.append("Run A: no must_have in top 5" + (f" (first at rank {first_rank})" if first_rank else " or top 10"))
            if missing_must:
                reasons.append(f"Run B: must_have not cited ({', '.join(missing_must)})")
        if prec is not None and prec < 0.5:
            reasons.append(f"Run B: citation precision {prec:.2f} ({len(off_key)} of {len(cited_exist)} cited ids off-key)")

        # severity for ordering: critical first, then by how much was lost
        badness = (100 * len(gfails)
                   + (10 if is_na and not na_ok else 0)
                   + (1 - (b_recall if b_recall is not None else 1)) * 10
                   + (1 - (rec10 if rec10 is not None else 1)) * 5
                   + (1 - (prec if prec is not None else 1)) * 5
                   + (2 if hit5 == 0 else 0))

        per_q.append({
            "id": qid, "type": qtype, "question": q["question"],
            "must_have": must, "acceptable": acc, "key_reason": k.get("reason", ""),
            "run_a": {"top10": top10, "hit@5": hit5, "hit@10": hit10, "recall@10": rec10,
                      "first_must_have_rank": first_rank, "relevant_in_top10": a_relevant_in_top10},
            "run_b": {"cited_ids": cited, "cited_ids_run_extraction": run_cited,
                      "citation_precision": prec, "citation_precision_run_extraction": prec_runext,
                      "must_have_recall": b_recall, "missing_must_have": missing_must,
                      "off_key_cited": off_key, "not_addressed_correct": na_ok,
                      "tool_call_count": rb.get("tool_call_count"), "answer": ans},
            "grounding": {"failures": len(gfails), "quotes_checked": len(quote_results),
                          "quotes_exact": sum(r["status"] == "exact" for r in quote_results),
                          "quotes_mismatch": sum(r["status"] == "mismatch" for r in quote_results),
                          "quotes_not_verse_text": sum(r["status"] == "not_verse_text" for r in quote_results),
                          "quotes": quote_results},
            "failed": bool(reasons), "failure_reasons": reasons, "badness": round(badness, 3),
        })

    # ---------------- aggregates
    types = []
    for q in per_q:
        if q["type"] not in types:
            types.append(q["type"])

    def agg(qs):
        return {
            "n": len(qs),
            "run_a": {"hit@5": mean(q["run_a"]["hit@5"] for q in qs),
                      "hit@10": mean(q["run_a"]["hit@10"] for q in qs),
                      "recall@10": mean(q["run_a"]["recall@10"] for q in qs)},
            "run_b": {"citation_precision": mean(q["run_b"]["citation_precision"] for q in qs),
                      "citation_precision_run_extraction": mean(q["run_b"]["citation_precision_run_extraction"] for q in qs),
                      "must_have_recall": mean(q["run_b"]["must_have_recall"] for q in qs),
                      "not_addressed_correct": mean(
                          (1 if q["run_b"]["not_addressed_correct"] else 0) if q["run_b"]["not_addressed_correct"] is not None else None
                          for q in qs)},
            "grounding_failures": sum(q["grounding"]["failures"] for q in qs),
            "failed_questions": sum(q["failed"] for q in qs),
        }

    by_type = {t: agg([q for q in per_q if q["type"] == t]) for t in types}
    overall = agg(per_q)
    overall["run_b"]["citation_precision_excl_not_addressed"] = mean(
        q["run_b"]["citation_precision"] for q in per_q if q["type"] != "not_addressed")
    na = [q for q in per_q if q["type"] == "not_addressed"]
    overall["run_b"]["not_addressed_correct_count"] = f"{sum(bool(q['run_b']['not_addressed_correct']) for q in na)}/{len(na)}"
    kinds = defaultdict(int)
    for g in grounding_failures:
        kinds[g.get("kind", g["check"])] += 1

    return {
        "run_date": run.get("run_date"),
        "inputs": {"run": None, "answer_key": None, "gita": None},
        "method": __doc__.split("Metrics", 1)[1].strip(),
        "overall": overall,
        "by_type": by_type,
        "grounding": {"critical_failures": len(grounding_failures),
                      "questions_affected": len({g["qid"] for g in grounding_failures}),
                      "by_kind": dict(kinds),
                      "quotes_checked": sum(q["grounding"]["quotes_checked"] for q in per_q),
                      "quotes_exact": sum(q["grounding"]["quotes_exact"] for q in per_q),
                      "quotes_not_verse_text": sum(q["grounding"]["quotes_not_verse_text"] for q in per_q),
                      "failures": grounding_failures},
        "questions": per_q,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--gita", default="data/gita.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--key-label", default="origin/eval-key:eval/answer_key.json")
    a = ap.parse_args()
    run = json.loads(Path(a.run).read_text())
    key = json.loads(Path(a.key).read_text())
    gita = json.loads(Path(a.gita).read_text())
    res = score(run, key, gita)
    res["inputs"] = {"run": a.run, "answer_key": a.key_label, "gita": a.gita}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    o = res["overall"]
    print(json.dumps({"overall": o, "grounding": {k: v for k, v in res["grounding"].items() if k != "failures"}}, indent=2))


if __name__ == "__main__":
    main()
