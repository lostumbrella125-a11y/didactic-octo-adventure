#!/usr/bin/env python3
"""Validate data/gita.json and data/gita.sqlite. Exits non-zero on any failure.

Checks:
  * 18 chapters with the standard verse counts (700 in total), ids unique and in order
  * no empty fields
  * every verse has a speaker (and addressee) from the allowed set; speaker totals are the
    conventional 574 / 84 / 41 / 1; speaker_secondary appears only on the split verses 1.21, 1.28
  * context is flagged as generated
  * sanskrit is Devanagari, transliteration is Latin (IAST)
  * the SQLite table holds exactly the same records as the JSON file
Text checks (see data/FIXES.md):
  * no stray or wrong characters in any text field: only the expected letters and punctuation,
    no ASCII '"' or ':' in Sanskrit/IAST, no zero-width or replacement characters, no mojibake,
    no double spaces, no space before punctuation, no leading/trailing whitespace on a line
  * the transliteration has one '||' (at the end) and an apostrophe for every avagraha (ऽ after
    -o/-e) in the Devanagari
  * the Devanagari, converted to IAST with indic_transliteration (or scripts/gita/translit.py when
    that package is not installed), matches the stored transliteration letter for letter after
    folding spacing, punctuation and nasal spellings; every remaining difference must be listed in
    data/corrections.json "accepted_mismatches" with an unchanged fingerprint
  * every translation is non-empty, carries no verse marker or footnote debris, equals the English
    printed for that verse in the Besant source snapshot, and shares no passage of 15+ words with the
    neighbouring verses; quotation marks are balanced within each chapter
"""
import hashlib
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = [47, 72, 43, 42, 29, 47, 30, 28, 34, 42, 55, 20, 34, 27, 20, 24, 28, 78]
FIELDS = ["id", "chapter", "verse", "sanskrit", "transliteration", "translation", "translator",
          "speaker", "addressee", "context"]
PEOPLE = {"Krishna", "Arjuna", "Sanjaya", "Dhritarashtra"}
SPEAKER_TOTALS = {"Krishna": 574, "Arjuna": 84, "Sanjaya": 41, "Dhritarashtra": 1}
SPLIT_VERSES = {"1.21": ("Arjuna", "Sanjaya"), "1.28": ("Sanjaya", "Arjuna")}  # id -> (speaker, speaker_secondary)
DEVA = re.compile(r"[ऀ-ॿ]")
# Quotations the printed source itself never closes (checked against the scan; see data/FIXES.md).
# opening verse -> last verse of that speech.
UNCLOSED_QUOTES = {"1.3": "1.11"}
sys.path.insert(0, os.path.join(ROOT, "scripts", "gita"))

# Characters allowed in each text field (besides letters checked separately).
DEVA_OK = re.compile(r"[\u0901-\u0903\u0905-\u0939\u093c-\u094d\u0950\u0960-\u0965 \n-]")
IAST_OK = re.compile(r"[a-zāīūṛṝḷḹṅñṭḍṇśṣṃḥ '|\n-]")
EN_OK = re.compile(r"[A-Za-z0-9âêîôûÂÊÎÔÛñṛṚ ,.;:!?'\"()—-]")
JUNK = re.compile(r"[\u200b-\u200f\u2060\ufeff\ufffd\x00-\x09\x0b-\x1f]|Ã|â€|&#|&[a-z]+;")


def iast_of(deva):
    try:
        from indic_transliteration import sanscript
        return sanscript.transliterate(deva, sanscript.DEVANAGARI, sanscript.IAST), "indic_transliteration"
    except ImportError:
        import translit
        return translit.deva_to_iast(deva), "scripts/gita/translit.py"


def fold(s):
    """Letters only, with the spelling differences that are not errors folded away: spacing,
    hyphens, punctuation, avagraha, nasal before a consonant written as anusvara or as the nasal
    letter, and the doubled consonant after r that older Devanagari prints use (वर्त्त)."""
    import unicodedata
    s = unicodedata.normalize("NFC", s).lower().replace("m̐", "ṃ").replace("~", "ṃ")
    s = re.sub(r"[\s|'’‘ऽ।॥.,;:!?\"()\[\]0-9-]", "", s)
    s = re.sub(r"[ṅñṇnm](?=[kgcjṭḍtdpbmnśṣsyrlvh])", "ṃ", s)
    return re.sub(r"r(k|g|c|j|ṭ|ḍ|t|d|p|b|m|y|v|n)\1", r"r\1", s)


def fingerprint(r):
    return hashlib.sha1((r["sanskrit"] + "\n\n" + r["transliteration"]).encode("utf-8")).hexdigest()[:12]


def ngrams(text, n=15):
    w = re.findall(r"[a-zâêîôûñṛ']+", text.lower())
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def main():
    errors = []

    def err(msg):
        errors.append(msg)

    with open(os.path.join(ROOT, "data", "gita.json"), encoding="utf-8") as f:
        recs = json.load(f)

    # counts
    if len(recs) != sum(EXPECTED):
        err(f"expected {sum(EXPECTED)} verses, found {len(recs)}")
    chapters = sorted({r.get("chapter") for r in recs})
    if chapters != list(range(1, 19)):
        err(f"expected chapters 1-18, found {chapters}")
    for ch in range(1, 19):
        vs = [r["verse"] for r in recs if r.get("chapter") == ch]
        if vs != list(range(1, EXPECTED[ch - 1] + 1)):
            err(f"chapter {ch}: expected verses 1..{EXPECTED[ch - 1]} in order, found {len(vs)} "
                f"(first/last {vs[:1]}/{vs[-1:]})")

    ids = [r.get("id") for r in recs]
    if len(set(ids)) != len(ids):
        err("duplicate ids")
    for r in recs:
        rid = r.get("id")
        if rid != f"{r.get('chapter')}.{r.get('verse')}":
            err(f"{rid}: id does not match chapter/verse")
        for k in FIELDS:
            v = r.get(k)
            if v is None or (isinstance(v, str) and not v.strip()):
                err(f"{rid}: empty field '{k}'")
        if r.get("speaker") not in PEOPLE:
            err(f"{rid}: missing or unknown speaker {r.get('speaker')!r}")
        if r.get("addressee") not in PEOPLE:
            err(f"{rid}: missing or unknown addressee {r.get('addressee')!r}")
        if r.get("addressee") == r.get("speaker"):
            err(f"{rid}: addressee equals speaker")
        if rid in SPLIT_VERSES:
            if (r.get("speaker"), r.get("speaker_secondary")) != SPLIT_VERSES[rid]:
                err(f"{rid}: expected speaker/speaker_secondary {SPLIT_VERSES[rid]}, "
                    f"found {(r.get('speaker'), r.get('speaker_secondary'))}")
        elif "speaker_secondary" in r:
            err(f"{rid}: speaker_secondary set on a verse without a mid-verse speaker change")
        if r.get("context_generated") is not True:
            err(f"{rid}: context not flagged as generated")
        if not DEVA.search(r.get("sanskrit") or ""):
            err(f"{rid}: sanskrit has no Devanagari")
        if DEVA.search(r.get("transliteration") or ""):
            err(f"{rid}: transliteration contains Devanagari")
        if DEVA.search(r.get("translation") or ""):
            err(f"{rid}: translation contains Devanagari")
        if not (r.get("speaker_basis") or "").strip():
            err(f"{rid}: no speaker_basis recorded")
        for k in ("sanskrit", "transliteration", "translation"):
            if not ((r.get("sources") or {}).get(k) or "").strip():
                err(f"{rid}: no source recorded for {k}")

    # ---- text checks ------------------------------------------------------------
    for r in recs:
        rid = r.get("id")
        for k, ok in (("sanskrit", DEVA_OK), ("transliteration", IAST_OK), ("translation", EN_OK),
                      ("context", EN_OK)):
            v = r.get(k) or ""
            bad = sorted({c for c in v if not ok.match(c)})
            if bad:
                err(f"{rid}: unexpected character(s) in {k}: {bad}")
            if JUNK.search(v):
                err(f"{rid}: zero-width, control, replacement or mojibake characters in {k}")
            if "  " in v or re.search(r"(^|\n) | ($|\n)", v):
                err(f"{rid}: double space or leading/trailing space in {k}")
            if k in ("transliteration", "translation", "context") and re.search(r" [,.;:!?]", v):
                err(f"{rid}: space before punctuation in {k}")
        tl = r.get("transliteration") or ""
        if not tl.endswith(" ||") or tl.count("||") != 1:
            err(f"{rid}: transliteration should have exactly one '||', at the end")
        if re.search(r"\S'|'(?![a-zāīūṛṝḷṅñṭḍṇśṣṃḥ])", tl):
            err(f"{rid}: avagraha apostrophe not written as \" 'x\" in the transliteration")
        n_dev = len(re.findall(r"[ोे]ऽ(?!ऽ)", r.get("sanskrit") or ""))
        n_tl = len(re.findall(r"[oe] '", tl))
        if n_dev > n_tl:
            err(f"{rid}: {n_dev} avagraha after -o/-e in the Devanagari but {n_tl} in the transliteration")
        en = r.get("translation") or ""
        if re.search(r"\(\d+\)|\[\d+\]|[*†‡§]|\bsic\b", en):
            err(f"{rid}: verse marker or footnote debris in translation")

    # Devanagari -> IAST diff against the stored transliteration
    with open(os.path.join(ROOT, "data", "corrections.json"), encoding="utf-8") as f:
        accepted = {a["id"]: a for a in json.load(f)["accepted_mismatches"]}
    engine = None
    mismatched = set()
    for r in recs:
        conv, engine = iast_of(r["sanskrit"])
        if fold(conv) != fold(r["transliteration"]):
            mismatched.add(r["id"])
            a = accepted.get(r["id"])
            if a is None:
                err(f"{r['id']}: transliteration does not match the Devanagari ({engine}) and is not "
                    "listed in data/corrections.json accepted_mismatches")
            elif a["fingerprint"] != fingerprint(r):
                err(f"{r['id']}: text changed since its accepted mismatch was reviewed "
                    f"(fingerprint {fingerprint(r)} != {a['fingerprint']}); re-check and update")
    for vid in sorted(set(accepted) - mismatched):
        err(f"{vid}: listed in accepted_mismatches but no longer differs; remove the entry")

    # translations: same as the source snapshot, no text from the neighbouring verse
    besant_dir = os.path.join(ROOT, "sources", "raw", "besant")
    if os.path.isdir(besant_dir):
        import parse_besant
        parsed, _ = parse_besant.parse(besant_dir)
        for r in recs:
            ch, v = r["chapter"], r["verse"]
            src = parsed.get((ch, v + 1 if ch == 13 else v), {}).get("english")  # Besant numbers ch. 13 from her extra 13.1
            if src is None or src.strip() != r["translation"]:
                err(f"{r['id']}: translation differs from the English printed for this verse in sources/raw/besant")
    for prev, cur in zip(recs, recs[1:]):
        if prev["chapter"] == cur["chapter"] and ngrams(prev["translation"]) & ngrams(cur["translation"]):
            err(f"{prev['id']}/{cur['id']}: translations share a passage of 15+ words")
    for ch in range(1, 19):
        open_at = None
        for r in (x for x in recs if x["chapter"] == ch):
            for i, c in enumerate(r["translation"]):
                if c != '"':
                    continue
                if i == 0 and open_at:
                    continue  # a quotation running on from the previous verse re-opens each verse
                open_at = None if open_at else r["id"]
            if open_at in UNCLOSED_QUOTES and UNCLOSED_QUOTES[open_at] == r["id"]:
                open_at = None
        if open_at:
            err(f"chapter {ch}: quotation opened in {open_at} is never closed")

    # sqlite agrees with json
    db = os.path.join(ROOT, "data", "gita.sqlite")
    if not os.path.exists(db):
        err("data/gita.sqlite missing")
    else:
        con = sqlite3.connect(db)
        rows = con.execute(f"SELECT {', '.join(FIELDS)}, speaker_secondary FROM verses "
                           "ORDER BY chapter, verse").fetchall()
        con.close()
        if len(rows) != len(recs):
            err(f"sqlite has {len(rows)} rows, json has {len(recs)}")
        for row, r in zip(rows, recs):
            if list(row) != [r[k] for k in FIELDS] + [r.get("speaker_secondary")]:
                err(f"{r['id']}: sqlite row differs from json")
                break

    by_speaker = {}
    for r in recs:
        by_speaker[r.get("speaker")] = by_speaker.get(r.get("speaker"), 0) + 1
    if by_speaker != SPEAKER_TOTALS:
        err(f"speaker totals {by_speaker} differ from the expected {SPEAKER_TOTALS}")
    print(f"transliteration diff ({engine}): {len(mismatched)} verse(s) differ from the Devanagari "
          f"({len(accepted)} reviewed differences listed in data/corrections.json)")
    print(f"{len(recs)} verses in {len(chapters)} chapters; speakers: "
          + ", ".join(f"{k} {v}" for k, v in sorted(by_speaker.items(), key=lambda x: -x[1])))
    if errors:
        print(f"FAILED: {len(errors)} problem(s)")
        for e in errors[:50]:
            print("  -", e)
        sys.exit(1)
    print("OK: all checks passed")


if __name__ == "__main__":
    main()
