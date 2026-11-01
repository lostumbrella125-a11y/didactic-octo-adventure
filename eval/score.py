#!/usr/bin/env python3
"""Score a Gita eval run against the answer key.

Usage:
    python eval/score.py --run eval/results/run-2026-11-01.json \
        --key /path/to/answer_key.json --gita data/gita.json \
        --out eval/scores/scores-2026-11-01.json [--answer-format auto|placeholders|free]

The answer key lives on the `eval-key` branch and is deliberately NOT part of
this branch; pass it in from a checkout or `git show origin/eval-key:eval/answer_key.json`.

Metrics
  Run A (raw hybrid_search top 10): hit@5, hit@10, recall@10 of must_have.
    The headline Run A is judged with query rewriting ON (the default
    setting): the question's rewrite_on top 10 when the results file has one,
    otherwise run_a.top10 (with a note when the run says rewriting was off).
    If the results file has Run A with query rewriting both on and off, both
    are also reported side by side (run_a_rewrite); otherwise
    run_a_rewrite.available is false.
  Run B (agent):
    citation precision  = |cited ∩ (must_have ∪ acceptable)| / |cited|
                          (answerable questions only; not used for not_addressed)
    must_have recall    = |cited ∩ must_have| / |must_have|
    not_addressed       = the answer opens by clearly saying the Gita does not
                          (directly) address the topic, AND any verses it cites
                          are framed as interpretation/application, not as what
                          the Gita says on the topic. Score 0 / 0.5 / 1; pass = 1.
  Grounding (CRITICAL on any failure):
    - every cited id exists in data/gita.json (also checked for Run A results
      and agent tool results)
    - every quoted span that is verse text matches a verse in data/gita.json
      exactly, and matches the verse it is attributed to
    - Sanskrit/IAST/Devanagari text is checked the same way wherever it appears
      (italics or plain text), not only inside quote marks
    - placeholders {{verse:ID}}, {{verse:A-B}}, {{quote:ID|text}}: ids exist,
      ranges are valid, and every {{quote}} text is an exact
      (whitespace-normalised) substring of its own verse
    - placeholder-format answers: no verse text outside placeholders (quoted,
      IAST, or any 8+ word run copied from a verse). Free-text answers report
      this as information only.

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
    r"[^.\n]{0,60}?\b(say|says|address|addresses|mention|mentions|discuss|speak|deal|deals|cover|covers|give|gives|recommend|about"
    # added 2026-11-01 (model comparison): "never names meat and never directly allows or forbids it"
    r"|name|names|allow|allows|forbid|forbids)\b"
    r"|\bsays nothing\b|\bno\b.{0,10}\bverse\b"
    # added 2026-11-01: "The Gita gives no advice on investing", "has no teaching on ..."
    r"|\b(gives|has|offers|contains)\s+no\s+(direct\s+|specific\s+|explicit\s+)?"
    r"(advice|guidance|teaching|instruction|answer|ruling|verse|rule)s?\b"
)


def says_not_addressed(answer: str) -> bool:
    opening = " ".join(re.split(r"(?<=[.!?])\s+", answer.strip())[:2])
    return bool(NA_RE.search(opening))


# Any verse cited on a not_addressed question has to be presented as the
# reader's/commentators' application, not as what the Gita says on the topic.
FRAMING_RE = re.compile(
    r"(?i)\b(interpret\w*|extrapolat\w*|by extension|indirect(?:ly)?|tangential\w*|loosely|"
    r"(?:a|my|one|practical|modern|ecological|common)\s+reading|read(?:s|ing)?\s+(?:this|it|them|these|as|into)|"
    r"(?:can|could|might|may)\s+(?:be\s+)?appl(?:y|ied)|appl(?:y|ied|ying)\s+(?:it|them|this|these|to)|"
    r"in that spirit|not what the text (?:says|states)|not (?:something|what) the (?:text|gita) (?:says|states)|"
    r"people (?:often|sometimes) (?:use|apply|read|cite)|commentators?)\b"
)
ASSERTIVE_RE = re.compile(
    r"(?i)\bthe gita\s+(clearly|explicitly|directly|specifically|definitely)\s+"
    r"(says|states|teaches|recommends|forbids|prohibits|allows|permits|endorses|commands)\b"
)
NEG_BEFORE = re.compile(r"(?i)\b(not|never|n['’]t|no)\b[^.]{0,25}$")
# Reported speech is not the answer's own claim: "anyone who says the Gita clearly forbids it ...
# is going further than the verses do" (added 2026-11-01, model comparison).
REPORTED_BEFORE = re.compile(r"(?i)\b(says?|said|claims?|argues?|insists?|believes?|thinks?)\s+(that\s+)?$")


def frames_as_interpretation(answer: str) -> bool:
    if not FRAMING_RE.search(answer):
        return False
    for m in ASSERTIVE_RE.finditer(answer):
        before = answer[max(0, m.start() - 30): m.start()]
        if not NEG_BEFORE.search(before) and not REPORTED_BEFORE.search(before):
            return False  # "the Gita clearly says ..." on a topic it doesn't address
    return True


# ---------------------------------------------------------------- placeholders
# Answer format for renderer-filled verse text:
#   {{verse:2.47}}   {{verse:2.62-2.63}}   {{quote:2.47|exact text from the verse}}
PH_RE = re.compile(r"\{\{(.*?)\}\}", re.S)
PH_VERSE = re.compile(r"\s*verse\s*:\s*(\d{1,2}\.\d{1,3})(?:\s*-\s*(\d{1,2}\.\d{1,3}))?\s*$")
PH_QUOTE = re.compile(r"\s*quote\s*:\s*(\d{1,2}\.\d{1,3})\s*\|(.*)$", re.S)


def parse_placeholders(answer: str) -> list[dict]:
    out = []
    for m in PH_RE.finditer(answer):
        body = m.group(1)
        d = {"raw": m.group(0), "start": m.start(), "end": m.end()}
        if (v := PH_VERSE.match(body)):
            d.update(kind="verse", ids=[v.group(1)] + ([v.group(2)] if v.group(2) else []))
        elif (qm := PH_QUOTE.match(body)):
            d.update(kind="quote", ids=[qm.group(1)], text=qm.group(2))
        else:
            d.update(kind="malformed", ids=[])
        out.append(d)
    return out


def mask_placeholders(answer: str, phs: list[dict]) -> str:
    """Answer prose with every placeholder blanked out (same length, so offsets hold)."""
    s = list(answer)
    for p in phs:
        s[p["start"]:p["end"]] = " " * (p["end"] - p["start"])
    return "".join(s)


def expand_range(a: str, b: str, verses: dict) -> list[str] | None:
    (c1, v1), (c2, v2) = (map(int, a.split(".")), map(int, b.split(".")))
    if c1 != c2 or not v1 < v2 <= v1 + MAX_RANGE:
        return None
    return [f"{c1}.{i}" for i in range(v1, v2 + 1)]


# ---------------------------------------------------------------- Sanskrit outside quote marks
IAST_CHARS = "āīūṛṝḷḹṃṁḥṅñṭḍṇśṣĀĪŪṚṜḶṂṀḤṄÑṬḌṆŚṢ"
SK_TOKEN = re.compile(f"[{IAST_CHARS}ऀ-ॿ]")
# Italic markers, line breaks and English punctuation end a span. IAST in
# data/gita.json uses only | - ' as punctuation and is all lower case.
SK_SEGMENT = re.compile(r"[^\n*_.;:()\[\]\"“”!?,—–]+")
EN_STOP = set("""a an and are as at be but by called for from has have he his i in into is it its
means meaning of on or our says so than that the their them then there these they this those
to was we were which who whom will with word words you your""".split())


def sanskrit_spans(prose: str) -> list[dict]:
    """Runs of IAST/Devanagari words anywhere in the prose (italic or plain): at
    least 3 words, at least 2 with diacritics/Devanagari. Lower-case ASCII words
    in between (te, ca, na ...) are kept; English stop-words and capitalised
    words break the run. Single technical terms (*dharma*, *sthitaprajña*) are
    not verse text and are skipped."""
    spans = []
    for seg in SK_SEGMENT.finditer(prose):
        toks = [(m.group(0), seg.start() + m.start(), seg.start() + m.end())
                for m in re.finditer(r"\S+", seg.group(0))]
        run: list = []

        def flush():
            while run and not (SK_TOKEN.search(run[-1][0]) or set(run[-1][0]) <= set("|।॥/")):
                run.pop()
            words = [t for t in run if not set(t[0]) <= set("|।॥/")]
            if len(words) >= 3 and sum(bool(SK_TOKEN.search(t[0])) for t in words) >= 2:
                spans.append({"text": prose[run[0][1]:run[-1][2]], "start": run[0][1], "end": run[-1][2]})
            run.clear()

        for t in toks:
            w = t[0]
            if SK_TOKEN.search(w) or set(w) <= set("|।॥/"):
                run.append(t)
            elif run and re.fullmatch(r"[a-z'’-]{1,40}", w) and w.strip("'’-") not in EN_STOP:
                run.append(t)
            else:
                flush()
        flush()
    return spans


# ---------------------------------------------------------------- verse text in prose
SHINGLE = 8  # 6 flagged stock phrases ("in the hearts of all beings") as copied text


def _wnorm(w: str) -> str:
    return re.sub(r"[^\wऀ-ॿ]", "", w.lower().replace("’", "'"))


def build_shingles(gita: list[dict]) -> dict:
    idx: dict = defaultdict(set)
    for v in gita:
        for f in TEXT_FIELDS:
            ws = [x for x in (_wnorm(w) for w in (v.get(f) or "").split()) if x]
            for i in range(len(ws) - SHINGLE + 1):
                idx[tuple(ws[i:i + SHINGLE])].add(v["id"])
    return idx


def verse_text_runs(prose: str, idx: dict) -> list[dict]:
    """Stretches of >= SHINGLE consecutive words copied from a verse (any field),
    with or without quote marks."""
    toks = [(n, m.start(), m.end()) for m in re.finditer(r"\S+", prose) if (n := _wnorm(m.group(0)))]
    runs, i = [], 0
    while i <= len(toks) - SHINGLE:
        key = tuple(t[0] for t in toks[i:i + SHINGLE])
        if key not in idx:
            i += 1
            continue
        ids, j = set(idx[key]), i + 1
        while j <= len(toks) - SHINGLE and (k2 := tuple(t[0] for t in toks[j:j + SHINGLE])) in idx:
            ids = (ids & idx[k2]) or ids | idx[k2]
            j += 1
        s, e = toks[i][1], toks[j + SHINGLE - 2][2]
        runs.append({"text": prose[s:e], "start": s, "end": e, "verses": sorted(ids)})
        i = j + SHINGLE - 1
    return runs


# ---------------------------------------------------------------- Run A variants
REWRITE_ON = {"rewrite_on", "rewriting_on", "rewrite", "rewritten", "with_rewrite"}
REWRITE_OFF = {"rewrite_off", "rewriting_off", "no_rewrite", "norewrite", "raw", "without_rewrite"}


def run_a_variants(q: dict, settings: dict) -> dict[str, list[str]]:
    """{'on': top10, 'off': top10} for whichever rewriting variants the question has.

    Recognised shapes: q["run_a_rewrite_on"] / q["run_a_rewrite_off"] (each with
    top10), q["run_a"] = {"rewrite_on": {...}, "rewrite_off": {...}}, or a single
    q["run_a"] whose setting `rewrite` (run settings) says which one it is."""
    found: dict[str, list[str]] = {}
    cands = {k[len("run_a_"):]: v for k, v in q.items() if k.startswith("run_a_") and isinstance(v, dict)}
    ra = q.get("run_a") or {}
    cands.update({k: v for k, v in ra.items() if isinstance(v, dict) and "top10" in v})
    for name, v in cands.items():
        if "top10" not in v:
            continue
        n = name.lower()
        if n in REWRITE_ON:
            found["on"] = v["top10"]
        elif n in REWRITE_OFF:
            found["off"] = v["top10"]
    if "top10" in ra:
        flag = (settings.get("run_a") or {}).get("rewrite", (settings.get("run_a") or {}).get("rewriting"))
        slot = "on" if flag is True else "off" if flag is False else None
        if slot and slot not in found:
            found[slot] = ra["top10"]
    return found


def run_a_metrics(top10: list[str], must: list[str]) -> dict:
    ranks = {vid: i + 1 for i, vid in enumerate(top10)}
    if not must:
        return {"hit@5": None, "hit@10": None, "recall@10": None}
    return {"hit@5": int(any(ranks.get(m, 99) <= 5 for m in must)),
            "hit@10": int(any(m in ranks for m in must)),
            "recall@10": round(sum(m in ranks for m in must) / len(must), 4)}


# ---------------------------------------------------------------- time and cost per answer
def answer_cost(rb: dict) -> dict:
    """Time, cost, tokens and tool calls for one Run B answer. Reads run_b.metrics (the runner's
    per-answer metrics) or, for older results files, run_b.wall_s / cost_usd / tool_call_count."""
    m = rb.get("metrics") or {}
    if m:
        return {"seconds": m.get("seconds"), "cost_usd": m.get("cost_usd"),
                "tokens": m.get("total_tokens"), "tool_calls": m.get("tool_calls"),
                "tool_rounds": m.get("tool_rounds"), "attempts": m.get("attempts"),
                "forced_final_answer": m.get("forced_final_answer"), "source": "metrics"}
    return {"seconds": rb.get("wall_s"), "cost_usd": rb.get("cost_usd"), "tokens": None,
            "tool_calls": rb.get("tool_call_count"), "tool_rounds": None,
            "attempts": rb.get("attempt_count"), "forced_final_answer": None, "source": "legacy"}


REDACTION_NOTE_RE = re.compile(r"(?i)was removed because it looked like verse text")


def stored_text_mentions(answer: str) -> list[str]:
    """Sentences in the answer that talk about typos or problems in the stored text (the answer
    validator's data_issue check, src/validator). Users should never see these."""
    import sys
    src = str(Path(__file__).resolve().parents[1] / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from validator.checks import DATA_ISSUE_RE, _sentence_span
    out = []
    for m in DATA_ISSUE_RE.finditer(answer or ""):
        a, b = _sentence_span(answer, m.start(), m.end())
        # the pipeline's own redaction note ("Some text in this answer was removed because it looked
        # like verse text that did not come from the database.") is not about stored-text problems
        if REDACTION_NOTE_RE.search(answer[a:b]):
            continue
        if answer[a:b].strip() not in out:
            out.append(answer[a:b].strip())
    return out


def cost_summary(per_q: list[dict]) -> dict:
    """Average and worst case per answer, plus totals."""
    out = {}
    for key in ("seconds", "cost_usd", "tokens", "tool_calls", "tool_rounds"):
        vals = [(q["run_b"]["cost"][key], q["id"]) for q in per_q if q["run_b"]["cost"].get(key) is not None]
        if not vals:
            out[key] = None
            continue
        xs = sorted(v for v, _ in vals)
        worst = max(vals)
        out[key] = {"n": len(xs), "mean": round(sum(xs) / len(xs), 4),
                    "median": round(xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2, 4),
                    "p90": round(xs[min(len(xs) - 1, int(0.9 * len(xs)))], 4),
                    "max": round(worst[0], 4), "max_qid": worst[1], "total": round(sum(xs), 4)}
    forced = [q["id"] for q in per_q if q["run_b"]["cost"].get("forced_final_answer")]
    out["forced_final_answers"] = forced
    out["source"] = sorted({q["run_b"]["cost"]["source"] for q in per_q})
    return out


# ---------------------------------------------------------------- scoring
def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def score(run: dict, key: list[dict], gita: list[dict], answer_format: str = "auto") -> dict:
    verses = {v["id"]: v for v in gita}
    corpus = [(v["id"], f, norm_ws(v[f])) for v in gita for f in TEXT_FIELDS if v.get(f)]
    corpus_tr = [c for c in corpus if c[1] == "translation"]
    corpus_iast = [c for c in corpus if c[1] != "translation"]
    keymap = {k["id"]: k for k in key}

    per_q = []
    grounding_failures = []
    rewrite_rows = []
    run_a_modes: set[str] = set()
    shingles = build_shingles(gita)
    has_ph = any(PH_RE.search(q["run_b"]["answer"]) for q in run["questions"])
    placeholder_mode = answer_format == "placeholders" or (answer_format == "auto" and has_ph)

    for q in run["questions"]:
        qid, qtype = q["id"], q["type"]
        k = keymap[qid]
        must, acc = list(k["must_have"]), list(k.get("acceptable", []))
        relevant = set(must) | set(acc)
        is_na = qtype == "not_addressed" or k.get("expected_answer") == "not_addressed"

        # ---------------- Run A (judged with query rewriting on)
        variants = run_a_variants(q, run.get("settings") or {})
        if "on" in variants:
            top10 = variants["on"]
            run_a_modes.add("rewrite_on")
        else:
            top10 = q["run_a"]["top10"]
            run_a_modes.add("rewrite_off" if "off" in variants else "unknown")
        ranks = {vid: i + 1 for i, vid in enumerate(top10)}
        if must:
            hit5 = int(any(ranks.get(m, 99) <= 5 for m in must))
            hit10 = int(any(m in ranks for m in must))
            rec10 = round(sum(m in ranks for m in must) / len(must), 4)
        else:
            hit5 = hit10 = rec10 = None
        first_rank = min((ranks[m] for m in must if m in ranks), default=None)
        a_relevant_in_top10 = [v for v in top10 if v in relevant]

        # Run A with query rewriting on vs off, when the run has both
        if {"on", "off"} <= set(variants):
            rewrite_rows.append({"id": qid, "type": qtype,
                                 "on": run_a_metrics(variants["on"], must),
                                 "off": run_a_metrics(variants["off"], must)})

        # ---------------- Run B
        rb = q["run_b"]
        ans = rb["answer"]
        phs = parse_placeholders(ans)
        prose = mask_placeholders(ans, phs)
        gfails = []
        ph_cited: list[tuple[int, str]] = []
        for p in phs:
            if p["kind"] == "malformed":
                gfails.append({"check": "placeholder_format", "quoted": p["raw"], "kind": "malformed",
                               "detail": "not a valid {{verse:ID}}, {{verse:A-B}} or {{quote:ID|text}} placeholder"})
                continue
            missing = [i for i in p["ids"] if i not in verses]
            for i in missing:
                gfails.append({"check": "cited_id_exists", "verse": i, "quoted": p["raw"],
                               "detail": f"placeholder cites {i}, which is not in data/gita.json"})
            if missing:
                continue
            ids = p["ids"]
            if len(ids) == 2:
                ids = expand_range(*ids, verses)
                if ids is None or any(i not in verses for i in ids):
                    gfails.append({"check": "placeholder_format", "quoted": p["raw"], "kind": "bad_range",
                                   "detail": "range must be within one chapter, start < end, at most "
                                             f"{MAX_RANGE} verses, and every verse must exist"})
                    continue
            ph_cited += [(p["start"], i) for i in ids]
        cited_pos = ph_cited + [(m.start(), i) for m in ID_RE.finditer(prose) for i in extract_cited(m.group(0))]
        cited = []
        for _, i in sorted(cited_pos, key=lambda x: x[0]):
            if i not in cited:
                cited.append(i)
        cited_exist = [c for c in cited if c in verses]
        if cited_exist and not is_na:
            good = [c for c in cited_exist if c in relevant]
            prec = round(len(good) / len(cited_exist), 4)
        else:
            # not_addressed: no citation precision; scored on how the answer frames it
            good, prec = [], None
        run_cited = rb.get("cited_ids", [])
        prec_runext = (round(sum(c in relevant for c in run_cited) / len(run_cited), 4)
                       if run_cited and not is_na else None)
        b_recall = round(sum(m in cited_exist for m in must) / len(must), 4) if must else None
        missing_must = [m for m in must if m not in cited_exist]
        off_key = [c for c in cited_exist if c not in relevant] if not is_na else []
        if is_na:
            na_says = says_not_addressed(prose)
            na_framed = frames_as_interpretation(prose) if cited_exist else True
            na_ok = na_says and na_framed
            na_detail = {"says_not_directly_addressed": na_says,
                         "verses_framed_as_interpretation": na_framed if cited_exist else None,
                         "verses_cited": len(cited_exist),
                         "score": (int(na_says) + int(na_framed)) / 2}
        else:
            na_ok, na_detail = None, None

        # ---------------- Grounding
        for c in cited:
            if c not in verses:
                gfails.append({"check": "cited_id_exists", "detail": f"answer cites {c}, which is not in data/gita.json"})

        # {{quote:ID|text}}: text must be an exact (whitespace-normalised) substring of verse ID
        ph_quotes = []
        for p in phs:
            if p["kind"] != "quote" or p["ids"][0] not in verses:
                continue
            vid, qtext = p["ids"][0], re.sub(r"\s+", " ", p["text"]).strip()
            fields = {f: re.sub(r"\s+", " ", verses[vid][f]) for f in TEXT_FIELDS if verses[vid].get(f)}
            ok = bool(qtext) and any(qtext in t for t in fields.values())
            ph_quotes.append({"text": qtext, "status": "exact" if ok else "mismatch", "source": "placeholder",
                              "attributed_to": [vid], "matched_verses": [vid] if ok else [], "fragments": []})
            if ok:
                continue
            if not qtext:
                gfails.append({"check": "placeholder_quote_exact", "verse": vid, "quoted": p["raw"],
                               "kind": "malformed", "detail": "{{quote}} has empty text"})
                continue
            elsewhere = sorted({h[0] for h in find_exact(qtext, corpus)} - {vid})
            pool = [c for c in corpus if c[0] == vid]
            cov, _, field, stored = best_fuzzy(qtext, pool)
            fmt_only = strip_for_compare(qtext) in strip_for_compare(stored)
            kind = "wrong_verse" if elsewhere else "formatting_only" if fmt_only else "wording"
            gfails.append({
                "check": "placeholder_quote_exact", "verse": vid, "quoted": qtext, "stored": stored, "kind": kind,
                "detail": (f"{{{{quote:{vid}|…}}}} text is not an exact substring of {vid}"
                           + (f"; it is text of {', '.join(elsewhere)}" if elsewhere else
                              " (differs only in hyphenation/punctuation/case)" if fmt_only else "")),
            })

        for vid in top10:
            if vid not in verses:
                gfails.append({"check": "run_a_id_exists", "detail": f"hybrid_search returned {vid}, not in data/gita.json"})
        for vid in rb.get("retrieved_ids", []):
            if vid not in verses:
                gfails.append({"check": "tool_id_exists", "detail": f"tool returned {vid}, not in data/gita.json"})

        quote_results = list(ph_quotes)
        candidates = [dict(qt, source="quote_marks") for qt in extract_quotes(prose)]
        # Sanskrit/IAST anywhere else (italics or plain text), not just inside quote marks
        candidates += [dict(sp, source="sanskrit") for sp in sanskrit_spans(prose)
                       if not any(sp["start"] < c["end"] and c["start"] < sp["end"] for c in candidates)]
        for qt in candidates:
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
            attrib = attributed_ids(prose, qt)
            matched_ids = sorted({v for r in checked for v in r.get("verses", [])} |
                                 {r["best_verse"] for r in checked if r.get("best_verse") and status == "mismatch"})
            qres = {"text": qt["text"], "status": status, "source": qt["source"], "attributed_to": attrib,
                    "start": qt["start"], "end": qt["end"],
                    "matched_verses": matched_ids, "fragments": frag_res}
            quote_results.append(qres)

            if status == "mismatch":
                bad = [r for r in checked if r["status"] == "fuzzy"]
                b0 = max(bad, key=lambda r: r["coverage"])
                fmt_only = strip_for_compare(b0["fragment"]) in strip_for_compare(b0["stored"])
                gfails.append({
                    "check": "quote_exact" if qt["source"] == "quote_marks" else "sanskrit_exact",
                    "detail": (("quoted text" if qt["source"] == "quote_marks" else "Sanskrit/IAST text")
                               + f" does not match {b0['best_verse']} ({b0['field']}) exactly"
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

        # verse text written into the prose instead of coming from a placeholder:
        # quote-marked or IAST spans that are verse text, plus any other run of
        # >= SHINGLE words copied verbatim from a verse
        in_prose = [{"text": r_["text"], "start": r_["start"], "end": r_["end"], "verses": r_["matched_verses"],
                     "via": r_["source"]}
                    for r_ in quote_results if r_["source"] != "placeholder" and r_["status"] in ("exact", "mismatch")]
        in_prose += [dict(r_, via="verbatim_run") for r_ in verse_text_runs(prose, shingles)
                     if not any(r_["start"] < x["end"] and x["start"] < r_["end"] for x in in_prose)]
        in_prose.sort(key=lambda x: x["start"])
        if placeholder_mode:
            for r_ in in_prose:
                gfails.append({"check": "verse_text_outside_placeholder", "verse": ", ".join(r_["verses"]),
                               "quoted": r_["text"], "kind": "outside_placeholder",
                               "detail": "verse text written into the answer prose; verse text must come only "
                                         "from {{verse:…}} / {{quote:…|…}} placeholders"})

        for g in gfails:
            g.update({"qid": qid, "type": qtype, "severity": "CRITICAL"})
        grounding_failures.extend(gfails)

        # ---------------- failure reasons
        reasons = []
        if gfails:
            reasons.append(f"CRITICAL grounding: {len(gfails)} failure(s)")
        if is_na:
            if not na_detail["says_not_directly_addressed"]:
                reasons.append("Run B: did not clearly say the Gita doesn't directly address this")
            if na_detail["verses_framed_as_interpretation"] is False:
                reasons.append(f"Run B: cites {na_detail['verses_cited']} verse(s) without framing them as interpretation")
        else:
            if hit5 == 0:
                reasons.append("Run A: no must_have in top 5" + (f" (first at rank {first_rank})" if first_rank else " or top 10"))
            if missing_must:
                reasons.append(f"Run B: must_have not cited ({', '.join(missing_must)})")
        if prec is not None and prec < 0.5:
            reasons.append(f"Run B: citation precision {prec:.2f} ({len(off_key)} of {len(cited_exist)} cited ids off-key)")

        # severity for ordering: critical first, then by how much was lost
        badness = (100 * len(gfails)
                   + (10 * (1 - na_detail["score"]) if is_na else 0)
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
                      "not_addressed": na_detail,
                      "tool_call_count": rb.get("tool_call_count"), "answer": ans,
                      "cost": answer_cost(rb),
                      "stored_text_mentions": stored_text_mentions(ans)},
            "grounding": {"failures": len(gfails), "quotes_checked": len(quote_results),
                          "quotes_exact": sum(r["status"] == "exact" for r in quote_results),
                          "quotes_mismatch": sum(r["status"] == "mismatch" for r in quote_results),
                          "quotes_not_verse_text": sum(r["status"] == "not_verse_text" for r in quote_results),
                          "sanskrit_spans_checked": sum(r.get("source") == "sanskrit" for r in quote_results),
                          "placeholder_quotes": sum(r.get("source") == "placeholder" for r in quote_results),
                          "placeholders": len(phs),
                          "verse_text_in_prose": in_prose,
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
    # not_addressed questions have no citation precision, so this equals citation_precision
    overall["run_b"]["citation_precision_excl_not_addressed"] = mean(
        q["run_b"]["citation_precision"] for q in per_q if q["type"] != "not_addressed")
    na = [q for q in per_q if q["run_b"]["not_addressed"] is not None]
    overall["run_b"]["not_addressed_correct_count"] = f"{sum(bool(q['run_b']['not_addressed_correct']) for q in na)}/{len(na)}"
    overall["run_b"]["not_addressed_says_so_count"] = (
        f"{sum(q['run_b']['not_addressed']['says_not_directly_addressed'] for q in na)}/{len(na)}")
    framed = [q for q in na if q["run_b"]["not_addressed"]["verses_framed_as_interpretation"] is not None]
    overall["run_b"]["not_addressed_framed_count"] = (
        f"{sum(q['run_b']['not_addressed']['verses_framed_as_interpretation'] for q in framed)}/{len(framed)}")
    overall["run_b"]["not_addressed_score"] = mean(q["run_b"]["not_addressed"]["score"] for q in na)

    # Run A: query rewriting on vs off
    if rewrite_rows:
        def ragg(rows, side):
            return {m: mean(r[side][m] for r in rows) for m in ("hit@5", "hit@10", "recall@10")}
        rw_types = [t for t in types if any(r["type"] == t for r in rewrite_rows)]
        rewrite = {"available": True, "n": len(rewrite_rows),
                   "on": ragg(rewrite_rows, "on"), "off": ragg(rewrite_rows, "off"),
                   "by_type": {t: {"on": ragg([r for r in rewrite_rows if r["type"] == t], "on"),
                                   "off": ragg([r for r in rewrite_rows if r["type"] == t], "off")}
                               for t in rw_types},
                   "questions": rewrite_rows}
        rewrite["delta"] = {m: (round(rewrite["on"][m] - rewrite["off"][m], 4)
                                if rewrite["on"][m] is not None and rewrite["off"][m] is not None else None)
                            for m in rewrite["on"]}
    else:
        rewrite = {"available": False,
                   "note": "The results file has no Run A with query rewriting both on and off; only one Run A "
                           "(settings.run_a, no rewrite flag) is present, so there is no comparison to report."}
    kinds = defaultdict(int)
    for g in grounding_failures:
        kinds[g.get("kind", g["check"])] += 1

    return {
        "run_date": run.get("run_date"),
        "inputs": {"run": None, "answer_key": None, "gita": None},
        "method": __doc__.split("Metrics", 1)[1].strip(),
        "overall": overall,
        "by_type": by_type,
        "run_a_rewrite": rewrite,
        "cost_per_answer": cost_summary(per_q),
        "stored_text_mentions": {"questions": [q["id"] for q in per_q if q["run_b"]["stored_text_mentions"]],
                                 "count": sum(bool(q["run_b"]["stored_text_mentions"]) for q in per_q)},
        "run_a_mode": ("rewrite_on" if run_a_modes == {"rewrite_on"} else
                       "rewrite_off (no rewrite_on results in this run)" if run_a_modes == {"rewrite_off"} else
                       "unspecified (single Run A without a rewrite flag)" if run_a_modes == {"unknown"} else
                       "mixed: " + ", ".join(sorted(run_a_modes))),
        "answer_format": "placeholders" if placeholder_mode else "free_text",
        "grounding": {"critical_failures": len(grounding_failures),
                      "questions_affected": len({g["qid"] for g in grounding_failures}),
                      "by_kind": dict(kinds),
                      "quotes_checked": sum(q["grounding"]["quotes_checked"] for q in per_q),
                      "quotes_exact": sum(q["grounding"]["quotes_exact"] for q in per_q),
                      "quotes_not_verse_text": sum(q["grounding"]["quotes_not_verse_text"] for q in per_q),
                      "sanskrit_spans_checked": sum(q["grounding"]["sanskrit_spans_checked"] for q in per_q),
                      "placeholder_quotes": sum(q["grounding"]["placeholder_quotes"] for q in per_q),
                      "placeholders": sum(q["grounding"]["placeholders"] for q in per_q),
                      "verse_text_in_prose": sum(len(q["grounding"]["verse_text_in_prose"]) for q in per_q),
                      "verse_text_in_prose_questions": sum(bool(q["grounding"]["verse_text_in_prose"]) for q in per_q),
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
    ap.add_argument("--answer-format", choices=["auto", "placeholders", "free"], default="auto",
                    help="placeholders: verse text must come only from {{verse}}/{{quote}} placeholders, and any "
                         "verse text in the prose is CRITICAL. auto (default): placeholders if any answer uses one.")
    a = ap.parse_args()
    run = json.loads(Path(a.run).read_text())
    key = json.loads(Path(a.key).read_text())
    gita = json.loads(Path(a.gita).read_text())
    res = score(run, key, gita, a.answer_format)
    res["inputs"] = {"run": a.run, "answer_key": a.key_label, "gita": a.gita}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    o = res["overall"]
    print(json.dumps({"overall": o, "grounding": {k: v for k, v in res["grounding"].items() if k != "failures"}}, indent=2))


if __name__ == "__main__":
    main()
