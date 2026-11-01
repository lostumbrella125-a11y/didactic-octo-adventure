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
"""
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
