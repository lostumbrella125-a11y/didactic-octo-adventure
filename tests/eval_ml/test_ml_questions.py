"""Every translated question exists for every language, with the right ids, types and script."""
import json
import re

import langdetect as L
import ml_helpers as H
import pytest

SCRIPT = {"hi": "deva", "mr": "deva", "hi-Latn": "latn", "ta": "taml", "te": "telu", "kn": "knda",
          "ml": "mlym", "bn": "beng", "gu": "gujr"}


def selection():
    return json.loads((H.ML / "selection.json").read_text())["ids"]


def base():
    return {q["id"]: q for q in json.loads((H.EVAL / "questions.json").read_text())}


def qset(code):
    return json.loads((H.ML / f"questions.{code}.json").read_text())


def test_selection_is_20_stratified_ids():
    ids, b = selection(), base()
    assert len(ids) == 20 and len(set(ids)) == 20
    assert all(i in b for i in ids)
    types = [b[i]["type"] for i in ids]
    for t in ("direct_lookup", "topic", "life_situation", "speaker_chapter", "not_addressed"):
        assert t in types, t
    assert types.count("not_addressed") >= 2 and types.count("direct_lookup") >= 2


def test_readme_lists_every_selected_id():
    text = (H.ML / "README.md").read_text()
    for i in selection():
        assert i in text, i


@pytest.mark.parametrize("code", H.LANG_CODES)
def test_question_set_complete(code):
    ids, b = selection(), base()
    rows = qset(code)
    assert [r["id"] for r in rows] == ids
    api_lang = "hi" if code == "hi-Latn" else code
    for r in rows:
        assert r["base_id"] == r["id"]
        assert r["language"] == api_lang
        assert r["eval_language"] == code
        assert r["type"] == b[r["id"]]["type"]
        assert isinstance(r["question"], str) and r["question"].strip()
        assert r["question"].strip() != b[r["id"]]["question"].strip()


@pytest.mark.parametrize("code", H.LANG_CODES)
def test_question_set_script(code):
    rows = qset(code)
    whole = " ".join(r["question"] for r in rows)
    assert L.script_fraction(whole, SCRIPT[code]) >= 0.9, code
    for r in rows:
        # each question is mostly in its script (names like "Gita"/"Krishna" removed first)
        assert L.script_fraction(L.prose_for_detection(r["question"]), SCRIPT[code]) >= 0.6 or \
            L.dominant_script(L.prose_for_detection(r["question"]))[2] == 0, (code, r["id"])


@pytest.mark.parametrize("code", H.LANG_CODES)
def test_question_set_language_detected(code):
    """Each question is detected as its language or is too short to tell (a bare reference);
    never as another language (covers Hindi vs Marathi and Hinglish vs English)."""
    rows = qset(code)
    got = {r["id"]: L.detect(r["question"]) for r in rows}
    wrong = {i: g for i, g in got.items() if g not in (code, None)}
    assert not wrong, wrong
    assert sum(g == code for g in got.values()) >= 18, got


def test_verse_references_kept_as_digits():
    b = base()
    for code in H.LANG_CODES:
        for r in qset(code):
            want = re.findall(r"\d+(?:[.:]\d+)?", b[r["id"]]["question"])
            got = re.findall(r"\d+(?:[.:]\d+)?", r["question"])
            assert sorted(want) == sorted(got), (code, r["id"], want, got)


def test_no_verse_text_in_questions():
    vs = H.verses()
    for code in H.LANG_CODES:
        for r in qset(code):
            for v in vs.values():
                assert v["translation"][:40] not in r["question"]
                assert v["sanskrit"].split("\n")[0][:20] not in r["question"]


def test_hindi_and_marathi_sets_differ():
    hi, mr = qset("hi"), qset("mr")
    same = [a["id"] for a, b in zip(hi, mr, strict=False) if a["question"] == b["question"]]
    assert same == ["dl-04"]  # a bare reference ("गीता 2.22") reads the same in both
