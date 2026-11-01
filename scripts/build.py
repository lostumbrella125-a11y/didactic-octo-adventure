#!/usr/bin/env python3
"""Build data/gita.json and data/gita.sqlite from the raw files in sources/raw/.

    python3 scripts/fetch_sources.py   # once (downloads into sources/raw/)
    python3 scripts/build.py
    python3 scripts/validate.py

Every verse text field is copied from a parsed source. The only transformations are:
  * the printed verse number at the end of a verse ("॥ ४७ ॥", "||47||") is removed
    (the closing danda is kept); speaker lines ("X uvāca") at the start of a verse are
    moved out of the verse text and used to derive the speaker;
  * where GRETIL's verse boundaries differ from Besant's (chapter 1), GRETIL's lines are
    regrouped to Besant's boundaries by line-level alignment, and each case is logged.
The `context` sentence is the one generated field; it is flagged with context_generated.
"""
import collections
import difflib
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "gita"))
import contexts  # noqa: E402
import parse_besant  # noqa: E402
import parse_gretil  # noqa: E402
import translit  # noqa: E402

ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "sources", "raw")
OUT = os.path.join(ROOT, "data")

# Standard 700-verse numbering (as in Śaṅkara's text): chapter 13 has 34 verses,
# without Arjuna's opening question "prakṛtiṃ puruṣaṃ caiva ...".
EXPECTED = [47, 72, 43, 42, 29, 47, 30, 28, 34, 42, 55, 20, 34, 27, 20, 24, 28, 78]

TRANSLATOR = "Annie Besant (The Bhagavad-Gita, 4th ed., 1922)"

SPEAKERS = {  # speaker named in the Sanskrit uvāca line -> schema value
    "धृतराष्ट्र": "Dhritarashtra",
    "सञ्जय": "Sanjaya",
    "अर्जुन": "Arjuna",
    "श्रीभगवान": "Krishna",  # "śrībhagavān uvāca" = "the Blessed Lord said"
}
GRETIL_SPEAKERS = {
    "dhṛtarāṣṭra": "Dhritarashtra", "saṃjaya": "Sanjaya", "sañjaya": "Sanjaya",
    "arjuna": "Arjuna", "śrī-bhagavān": "Krishna", "śrībhagavān": "Krishna",
}
ENGLISH_SPEAKERS = {
    "Dhritarâshtra said:": "Dhritarashtra", "Sanjaya said:": "Sanjaya",
    "Arjuna said:": "Arjuna", "The Blessed Lord said:": "Krishna",
}
# Verses where Besant prints a speaker line (X uvāca) in the middle of the verse.
# "after": the verse is assigned to the speaker who starts mid-verse; "before": to the
# speaker at its start. The other one goes in `speaker_secondary`. This follows the
# conventional attribution behind the usual 574 / 84 / 41 / 1 tally: 1.21 opens Arjuna's
# request (continued in 1.22-23), while 1.28 is mostly Sanjaya's narration.
SPLIT_VERSE_PRIMARY = {"1.21": "after", "1.28": "before"}
# Who each speaker is talking to in the frame dialogue of the Gita.
ADDRESSEE = {"Dhritarashtra": "Sanjaya", "Sanjaya": "Dhritarashtra", "Arjuna": "Krishna", "Krishna": "Arjuna"}

DEVA_NUM_RE = re.compile(r"\s*॥\s*[०-९]+\s*॥\s*$")
IAST_NUM_RE = re.compile(r"\s*\|\|\s*\d+\s*\|+\s*$")
DEVA_UVACA_LINE = re.compile(r"^(?P<who>\S+?)\s*(?:उवाच|ुवाच)\s*।?$")


def strip_deva_num(text):
    return DEVA_NUM_RE.sub(" ॥", text)


def strip_iast_num(text):
    return IAST_NUM_RE.sub(" ||", text)


def sim(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def align(a, b):
    """Monotonic alignment of two lists of skeleton strings. A step may pair one item
    of `a` with one or two consecutive items of `b` (or two of `a` with one of `b`),
    because editions print long-metre verses as either 2 or 4 lines.
    Returns a list of (list_of_a_indices, list_of_b_indices)."""
    n, m = len(a), len(b)
    NEG = float("-inf")
    S = [[NEG] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    S[0][0] = 0.0
    steps = [(1, 1), (1, 2), (2, 1), (1, 0), (0, 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue
            best, arg = NEG, None
            for di, dj in steps:
                pi, pj = i - di, j - dj
                if pi < 0 or pj < 0 or S[pi][pj] == NEG:
                    continue
                if di and dj:
                    s = sim("".join(a[pi:i]), "".join(b[pj:j]))
                    if s < 0.6:
                        continue
                    score = S[pi][pj] + s * (di + dj)
                else:
                    score = S[pi][pj] - 0.5  # leave an item unmatched
                if score > best:
                    best, arg = score, (di, dj)
            S[i][j], back[i][j] = best, arg
    pairs, i, j = [], n, m
    while i > 0 or j > 0:
        di, dj = back[i][j]
        if di and dj:
            pairs.append((list(range(i - di, i)), list(range(j - dj, j))))
        i, j = i - di, j - dj
    return pairs[::-1]


def apply_corrections(records, note):
    """Apply the hand-checked corrections in data/corrections.json (documented in data/FIXES.md).

    Each correction replaces `before` with `after` in one field of one verse. `before` must occur
    exactly once in the field as built from the raw sources, otherwise the build stops: a source
    or parser change must not silently skip or misapply a correction.
    """
    path = os.path.join(OUT, "corrections.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        corrections = json.load(f)["corrections"]
    by_id = {r["id"]: r for r in records}
    for c in corrections:
        rec = by_id.get(c["id"])
        if rec is None:
            raise SystemExit(f"correction for unknown verse {c['id']}")
        text = rec[c["field"]]
        if text.count(c["before"]) != 1:
            raise SystemExit(f"{c['id']} {c['field']}: correction text {c['before']!r} found "
                             f"{text.count(c['before'])} times (expected once)")
        rec[c["field"]] = text.replace(c["before"], c["after"])
        if "(corrected" not in rec["sources"][c["field"]]:
            rec["sources"][c["field"]] += " (corrected, see data/FIXES.md)"
        note("correction", c["kind"], c["id"], f"{c['field']}: {c['before']!r} -> {c['after']!r}")


def main():
    log = []

    def note(source, typ, vid, detail):
        log.append({"source": source, "type": typ, "id": vid, "detail": detail})

    manifest = os.path.join(RAW, "MANIFEST.sha256")
    if os.path.exists(manifest):
        import hashlib
        with open(manifest) as f:
            for line in f:
                digest, name = line.split(None, 1)
                path = os.path.join(RAW, name.strip())
                with open(path, "rb") as g:
                    if hashlib.sha256(g.read()).hexdigest() != digest:
                        print(f"warning: {name.strip()} differs from sources/raw/MANIFEST.sha256")
    besant, blog = parse_besant.parse(os.path.join(RAW, "besant"))
    gretil, glog = parse_gretil.parse(os.path.join(RAW, "gretil", "sa_bhagavadgItA-4comm.xml"))
    log += blog + glog

    # ---- numbering: Besant -> standard 700 ---------------------------------------
    canon = {}  # (ch, v) -> besant record
    extra = []
    for (ch, n), rec in sorted(besant.items()):
        if ch == 13:
            if n == 1:
                extra.append({"chapter": 13, "besant_number": "13.1", "speaker_line": rec["uvaca"],
                              "sanskrit": strip_deva_num(rec["devanagari"]), "translation": rec["english"],
                              "translator": TRANSLATOR,
                              "note": "Printed by Besant as 13.1 but not part of the standard 700-verse count; "
                                      "absent from the GRETIL text. Kept here, excluded from data/gita.json."})
                continue
            canon[(ch, n - 1)] = dict(rec, besant_number=f"{ch}.{n}")
        else:
            canon[(ch, n)] = dict(rec, besant_number=f"{ch}.{n}")
    note("besant", "numbering_mismatch", "13.1-13.35",
         "Besant numbers chapter 13 as 35 verses: her 13.1 is Arjuna's question 'prakṛtiṃ puruṣaṃ caiva ...', "
         "which is not counted in the standard 700. Besant 13.N is stored as 13.(N-1); her 13.1 is kept in "
         "data/extra_verses.json.")

    gcount = collections.Counter(c for c, _ in gretil)
    bcount = collections.Counter(c for c, _ in besant)
    for ch in range(1, 19):
        if gcount[ch] != EXPECTED[ch - 1]:
            note("gretil", "numbering_mismatch", f"{ch}",
                 f"GRETIL (Gauḍīya 4-commentary edition) has {gcount[ch]} verses in chapter {ch}; standard count is {EXPECTED[ch - 1]}")
        if bcount[ch] != EXPECTED[ch - 1]:
            note("besant", "numbering_mismatch", f"{ch}",
                 f"Besant has {bcount[ch]} verses in chapter {ch}; standard count is {EXPECTED[ch - 1]}")

    # Optional numbering-only cross-check against gita/gita (no text is taken from it).
    gg_path = os.path.join(RAW, "gita-gita", "verse.json")
    if os.path.exists(gg_path):
        with open(gg_path, encoding="utf-8") as f:
            gg = json.load(f)
        ggc = collections.Counter(v["chapter_number"] for v in gg)
        for ch in range(1, 19):
            if ggc[ch] != EXPECTED[ch - 1]:
                note("gita-gita", "numbering_mismatch", f"{ch}",
                     f"gita/gita verse.json has {ggc[ch]} verses in chapter {ch}; standard count is {EXPECTED[ch - 1]} "
                     "(numbering cross-check only; no text used from this dataset)")

    # ---- transliteration: align GRETIL lines to Besant lines, per chapter --------
    translit_by_verse = {}
    for ch in range(1, 19):
        b_lines, b_owner = [], []
        for v in range(1, EXPECTED[ch - 1] + 1):
            for line in canon[(ch, v)]["devanagari"].split("\n"):
                if DEVA_UVACA_LINE.match(line.strip()):
                    continue  # mid-verse speaker line; not in GRETIL's verse lines
                b_lines.append(translit.skeleton(translit.deva_to_iast(line)))
                b_owner.append(v)
        g_lines, g_text, g_owner = [], [], []
        for (gc, gv), rec in sorted(gretil.items()):
            if gc != ch:
                continue
            for line in rec["iast"].split("\n"):
                g_lines.append(translit.skeleton(line))
                g_text.append(line)
                g_owner.append(gv)
        pairs = align(b_lines, g_lines)
        got = collections.defaultdict(list)  # canonical verse -> [(gretil line idx)]
        matched_g = set()
        matched_b = set()
        for bis, gis in pairs:
            owners = {b_owner[bi] for bi in bis}
            if len(owners) > 1:
                note("align", "line_spans_verses", f"{ch}.{min(owners)}",
                     f"one GRETIL line group matched Besant lines of verses {sorted(owners)}")
            for gi in gis:
                got[b_owner[bis[0]]].append(gi)
                matched_g.add(gi)
            matched_b.update(bis)
        for gi in range(len(g_lines)):
            if gi not in matched_g:
                note("gretil", "line_unaligned", f"{ch}.{g_owner[gi]}",
                     f"GRETIL line not matched to any Besant line: {g_text[gi]}")
        for bi in range(len(b_lines)):
            if bi not in matched_b:
                note("align", "line_unmatched", f"{ch}.{b_owner[bi]}",
                     "a Besant line has no matching GRETIL line")
        for v in range(1, EXPECTED[ch - 1] + 1):
            idxs = sorted(set(got.get(v, [])))
            if not idxs:
                translit_by_verse[(ch, v)] = None
                continue
            owners = sorted({g_owner[i] for i in idxs})
            text = "\n".join(strip_iast_num(g_text[i]) for i in idxs)
            src = "GRETIL " + ", ".join(f"BhG {ch}.{o}" for o in owners)
            if owners != [v]:
                note("align", "resegmented", f"{ch}.{v}",
                     f"verse boundaries differ: transliteration for standard {ch}.{v} assembled from GRETIL "
                     f"line(s) of {', '.join(f'{ch}.{o}' for o in owners)}")
            # whole-verse similarity, to surface real textual variants between editions
            bsk = translit.skeleton(translit.deva_to_iast(canon[(ch, v)]["devanagari"]))
            s = sim(bsk, translit.skeleton(text))
            if s < 0.8:
                note("align", "low_similarity", f"{ch}.{v}",
                     f"Besant Devanagari and GRETIL IAST agree only {s:.2f} (letter skeletons); readings differ")
            translit_by_verse[(ch, v)] = (text, src)

    # ---- speakers ---------------------------------------------------------------
    records = []
    current, basis_at = None, None
    for ch in range(1, 19):
        for v in range(1, EXPECTED[ch - 1] + 1):
            vid = f"{ch}.{v}"
            b = canon[(ch, v)]
            g = gretil.get((ch, v))
            uv_b = b["uvaca"]
            uv_g = g["uvaca"] if g else None
            if ch == 13 and v == 1:
                # Besant's extra 13.1 (Arjuna) precedes; this verse opens with the Lord's reply.
                pass
            if uv_b:
                who = DEVA_UVACA_LINE.match(uv_b).group("who")
                current, basis_at = SPEAKERS[who], f"'{uv_b}' before {vid} (Besant)"
            if bool(uv_b) != bool(uv_g) and g is not None:
                note("speaker", "uvaca_presence_differs", vid,
                     f"speaker line at start of verse: Besant {uv_b!r}, GRETIL {uv_g!r}")
            elif uv_b and uv_g:
                gwho = re.sub(r"\s*uvāca.*$", "", uv_g).strip()
                if GRETIL_SPEAKERS.get(gwho) != current:
                    note("speaker", "uvaca_speaker_differs", vid, f"Besant {uv_b!r} vs GRETIL {uv_g!r}")
            en_said = ENGLISH_SPEAKERS.get(b["said"]) if b["said"] else None
            if bool(en_said) != bool(uv_b) or (en_said and en_said != current):
                note("speaker", "english_said_line_differs", vid,
                     f"Sanskrit speaker line {uv_b!r} vs English {b['said']!r}")
            if current is None:
                raise SystemExit(f"no speaker established before {vid}")
            speaker = current
            mid = [ln for ln in b["devanagari"].split("\n") if DEVA_UVACA_LINE.match(ln.strip())]
            sanskrit_lines = [ln for ln in b["devanagari"].split("\n")]
            basis = f"speaker line {basis_at}" if basis_at.endswith(f"before {vid} (Besant)") \
                else f"continues from speaker line {basis_at}"
            secondary = None
            if mid:
                newwho = SPEAKERS[DEVA_UVACA_LINE.match(mid[0].strip()).group("who")]
                rule = SPLIT_VERSE_PRIMARY.get(vid)
                if rule is None:
                    raise SystemExit(f"{vid}: mid-verse speaker line with no rule in SPLIT_VERSE_PRIMARY")
                if rule == "after":
                    speaker, secondary = newwho, speaker
                else:
                    secondary = newwho
                note("speaker", "mid_verse_speaker_change", vid,
                     f"'{mid[0].strip()}' occurs inside the verse; verse assigned to {speaker} "
                     f"({'speaker after the line' if rule == 'after' else 'speaker at its start'}, by the "
                     f"conventional attribution), speaker_secondary = {secondary}; "
                     f"{newwho} speaks from the next verse on")
                basis += (f"; '{mid[0].strip()}' occurs mid-verse; primary speaker = "
                          f"{'the one after' if rule == 'after' else 'the one before'} that line by convention")
                current, basis_at = newwho, f"'{mid[0].strip()}' inside {vid} (Besant)"
            tl = translit_by_verse.get((ch, v))
            if tl is None:
                text = strip_iast_num(translit.deva_to_iast(b["devanagari"]))
                tl = (text, "derived: mechanical IAST transliteration of Besant's Devanagari (no GRETIL match)")
                note("align", "transliteration_fallback", vid, tl[1])
            odd = sorted(set(re.findall(r"[^ऀ-ॿ\s‌‍-]", b["devanagari"])))
            if odd:
                note("besant", "non_devanagari_char", vid,
                     f"Sanskrit transcription contains {odd} (e.g. ASCII ':' typed for visarga 'ः'); see data/corrections.json")
            ctx = contexts.context_for(ch, v)
            rec = {
                "id": vid,
                "chapter": ch,
                "verse": v,
                "sanskrit": strip_deva_num("\n".join(sanskrit_lines)),
                "transliteration": tl[0],
                "translation": b["english"],
                "translator": TRANSLATOR,
                "speaker": speaker,
                "addressee": ADDRESSEE[speaker],
                "context": ctx,
                "context_generated": True,
                "speaker_basis": basis,
                "sources": {
                    "sanskrit": f"Besant 1922 (Wikisource rev {b['revid']}), printed as {b['besant_number']}",
                    "transliteration": tl[1],
                    "translation": f"Besant 1922 (Wikisource rev {b['revid']}), printed as {b['besant_number']}",
                },
            }
            if secondary:
                # Only on verses whose speaker changes mid-verse (1.21, 1.28).
                rec["speaker_secondary"] = secondary
            records.append(rec)

    apply_corrections(records, note)

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "gita.json"), "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(OUT, "extra_verses.json"), "w", encoding="utf-8") as f:
        json.dump(extra, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(os.path.join(OUT, "build_log.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)
        f.write("\n")

    db_path = os.path.join(OUT, "gita.sqlite")
    if os.path.exists(db_path):
        os.remove(db_path)
    con = sqlite3.connect(db_path)
    con.executescript("""
        CREATE TABLE verses (
            id TEXT PRIMARY KEY, chapter INTEGER NOT NULL, verse INTEGER NOT NULL,
            sanskrit TEXT NOT NULL, transliteration TEXT NOT NULL, translation TEXT NOT NULL,
            translator TEXT NOT NULL, speaker TEXT NOT NULL, addressee TEXT NOT NULL,
            context TEXT NOT NULL, context_generated INTEGER NOT NULL, speaker_basis TEXT NOT NULL,
            source_sanskrit TEXT NOT NULL, source_transliteration TEXT NOT NULL, source_translation TEXT NOT NULL,
            speaker_secondary TEXT,
            UNIQUE (chapter, verse));
        CREATE TABLE extra_verses (chapter INTEGER, besant_number TEXT, speaker_line TEXT,
            sanskrit TEXT, translation TEXT, translator TEXT, note TEXT);
        CREATE TABLE build_log (source TEXT, type TEXT, id TEXT, detail TEXT);
    """)
    con.executemany(
        "INSERT INTO verses VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(r["id"], r["chapter"], r["verse"], r["sanskrit"], r["transliteration"], r["translation"],
          r["translator"], r["speaker"], r["addressee"], r["context"], int(r["context_generated"]),
          r["speaker_basis"], r["sources"]["sanskrit"], r["sources"]["transliteration"],
          r["sources"]["translation"], r.get("speaker_secondary")) for r in records])
    con.executemany("INSERT INTO extra_verses VALUES (?,?,?,?,?,?,?)",
                    [(e["chapter"], e["besant_number"], e["speaker_line"], e["sanskrit"], e["translation"],
                      e["translator"], e["note"]) for e in extra])
    con.executemany("INSERT INTO build_log VALUES (?,?,?,?)",
                    [(x["source"], x["type"], x["id"], x["detail"]) for x in log])
    con.commit()
    con.close()

    by_type = collections.Counter((x["source"], x["type"]) for x in log)
    print(f"wrote {len(records)} verses, {len(extra)} extra verse(s), {len(log)} log entries")
    for (s, t), c in sorted(by_type.items()):
        print(f"  {s:10s} {t:28s} {c}")


if __name__ == "__main__":
    main()
