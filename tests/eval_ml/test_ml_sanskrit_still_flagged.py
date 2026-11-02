"""The Hindi/Marathi scorer fixes must not let real Sanskrit verse text through.

score_ml.is_hindi_prose_false_positive reclassifies a flagged Devanagari span as prose in hi/mr
answers. These tests check, over all 700 stored verses, that no real verse text (Devanagari or
IAST) is ever reclassified. They also check, end to end through score_all, that a Hindi or Marathi
answer containing verse text is still a grounding failure and is not ready.
"""
import re

import ml_helpers as H
import pytest

api_run = H.load_module("api_run", H.EVAL / "api_run.py")
score_ml = H.load_module("score_ml", H.ML / "score_ml.py")

CHECKS = ("sanskrit_exact", "verse_text_outside_placeholder")
DEVA_WORD = re.compile("[ऀ-ॣ०-ॿ]+")


@pytest.fixture(scope="module")
def vs():
    return H.verses()


def _f(quoted, check):
    return {"check": check, "quoted": quoted, "qid": "x", "severity": "CRITICAL"}


def _lines(text: str) -> list[str]:
    """Printed half-lines of a verse, without dandas and verse-end markers."""
    out = []
    for part in re.split(r"[\n।॥|]+", text):
        part = part.strip()
        if len(part.split()) >= 1 and part:
            out.append(part)
    return out


def test_every_stored_devanagari_line_stays_flagged(vs):
    bad = []
    for vid, v in vs.items():
        for line in _lines(v["sanskrit"]):
            if len(DEVA_WORD.findall(line)) < 2:
                continue  # a single word can't be told apart from prose by either check
            for check in CHECKS:
                if score_ml.is_hindi_prose_false_positive(_f(line, check), vs):
                    bad.append((vid, check, line))
    assert not bad, bad[:10]


def test_every_two_word_devanagari_fragment_stays_flagged(vs):
    """Any two consecutive words copied from a stored verse (the shortest span the bigram check covers)."""
    bad = []
    for vid, v in vs.items():
        words = DEVA_WORD.findall(v["sanskrit"])
        for a, b in zip(words, words[1:], strict=False):
            if score_ml.is_hindi_prose_false_positive(_f(f"{a} {b}", "sanskrit_exact"), vs):
                bad.append((vid, a, b))
    assert not bad, bad[:10]


def test_every_stored_iast_line_stays_flagged(vs):
    bad = []
    for vid, v in vs.items():
        for line in _lines(v["transliteration"]):
            for check in CHECKS:
                if score_ml.is_hindi_prose_false_positive(_f(line, check), vs):
                    bad.append((vid, check, line))
    assert not bad, bad[:10]


def test_mixed_devanagari_and_iast_span_stays_flagged(vs):
    v = vs["2.47"]
    span = _lines(v["sanskrit"])[0] + " " + _lines(v["transliteration"])[0]
    for check in CHECKS:
        assert not score_ml.is_hindi_prose_false_positive(_f(span, check), vs)


def test_misquoted_sanskrit_stays_flagged(vs):
    """Verse text with one word changed is a misquote, not prose."""
    words = DEVA_WORD.findall(vs["2.47"]["sanskrit"])
    misquote = " ".join(words[:2] + ["फलेषुकदा"] + words[3:5])
    assert not score_ml.is_hindi_prose_false_positive(_f(misquote, "sanskrit_exact"), vs)


# ------------------------------------------------------------------ end to end through score_all
KEY = [{"id": "syn-topic", "must_have": ["2.62", "2.63"], "acceptable": []}]
IDS = ["syn-topic"]


def _run(code: str, vs: dict, extra: str | None = None) -> dict:
    blocks = H.answer_blocks(code, ["2.62", "2.63"], vs)
    if extra:
        blocks[-1]["markdown"] += "\n" + extra + "\n"
    q = H.result_question("syn-topic", "topic", code, blocks, vs, api_run)
    return {"run_id": f"synthetic-{code}", "questions": [q]}


def _score(code: str, vs: dict, extra: str | None) -> dict:
    res = score_ml.score_all(_run("en", vs), {code: _run(code, vs, extra)}, KEY, vs, IDS)
    return next(x for x in res["languages"] if x["language"] == code)


@pytest.mark.parametrize("code", ["hi", "mr"])
def test_clean_hindi_marathi_answer_is_ready(code, vs):
    x = _score(code, vs, None)
    assert x["ready"], x["reasons"]
    assert x["grounding_failures"] == 0


SPANS = {
    "devanagari_line": lambda vs: _lines(vs["2.47"]["sanskrit"])[0],
    "devanagari_full_verse": lambda vs: vs["2.47"]["sanskrit"].replace("\n", " "),
    "iast_line": lambda vs: _lines(vs["2.47"]["transliteration"])[0],
    "iast_italic": lambda vs: "*" + _lines(vs["2.47"]["transliteration"])[0] + "*",
    "devanagari_other_verse": lambda vs: _lines(vs["18.66"]["sanskrit"])[0],
}


@pytest.mark.parametrize("code", ["hi", "mr"])
@pytest.mark.parametrize("kind", sorted(SPANS))
def test_verse_text_in_hindi_marathi_answer_is_a_failure(code, kind, vs):
    span = SPANS[kind](vs)
    x = _score(code, vs, span)
    assert not x["ready"], (code, kind, span)
    assert x["grounding_failures"] >= 1, (code, kind, x["reasons"])
    # nothing from the verse was waved through as Hindi/Marathi prose
    assert not any(DEVA_WORD.search(r.get("quoted") or "") and r.get("quoted") in span
                   for r in x.get("reclassified_as_prose", [])), x.get("reclassified_as_prose")


PROSE = "यह ज्ञान का और कर्म का मेल है।"  # the hi sc-01 phrase the loosening reclassifies as prose


def test_loosened_phrase_alone_is_reclassified(vs):
    x = _score("hi", vs, PROSE)
    assert x["ready"], x["reasons"]


@pytest.mark.parametrize("code", ["hi", "mr"])
@pytest.mark.parametrize("kind", ["devanagari_line", "iast_line", "devanagari_other_verse"])
def test_verse_text_next_to_loosened_phrase_is_still_a_failure(code, kind, vs):
    # The Hindi/Marathi loosening may wave the prose phrase through, but never the verse beside it.
    span = SPANS[kind](vs)
    x = _score(code, vs, PROSE + "\n\n" + span)
    assert not x["ready"], (code, kind)
    assert x["grounding_failures"] >= 1, (code, kind, x["reasons"])
    assert not any(r.get("quoted") and r["quoted"] in span for r in x.get("reclassified_as_prose", []))
