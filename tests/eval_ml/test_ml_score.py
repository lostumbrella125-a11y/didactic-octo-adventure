"""score_ml on synthetic results: passing, failing recall, wrong language, tampered card, missing results."""
import copy
import json
import re

import ml_helpers as H
import pytest

api_run = H.load_module("api_run", H.EVAL / "api_run.py")
score_ml = H.load_module("score_ml", H.ML / "score_ml.py")

# Synthetic key and question ids for these tests only (made up; not the real answer key).
KEY = [{"id": "syn-topic", "must_have": ["2.62", "2.63"], "acceptable": ["3.37"]},
       {"id": "syn-life", "must_have": ["2.27"], "acceptable": ["2.13"]},
       {"id": "syn-na", "must_have": [], "acceptable": []}]
IDS = [k["id"] for k in KEY]
TYPES = ["topic", "life_situation", "not_addressed"]
GOOD = [["2.62", "2.63"], ["2.27"], []]


@pytest.fixture(scope="module")
def vs():
    return H.verses()


def make_run(code, cites, vs, prose_lang=None):
    quote = re.split(r"[;,]", vs["2.63"]["translation"])[0]
    qs = [H.result_question(i, t, code, H.answer_blocks(code, c, vs, prose_lang=prose_lang,
                                                       quote=("2.63", quote) if c else None), vs, api_run)
          for i, t, c in zip(IDS, TYPES, cites, strict=False)]
    return {"run_id": f"synthetic-{code}", "questions": qs}


@pytest.fixture(scope="module")
def result(vs):
    en = make_run("en", GOOD, vs)
    runs = {
        "ta": make_run("ta", GOOD, vs),                                  # passes
        "te": make_run("te", [["2.62"], [], []], vs),                    # recall 50% vs 100%
        "kn": make_run("kn", GOOD, vs, prose_lang="en"),                 # answers in English
        "ml": make_run("ml", GOOD, vs),                                  # tampered card below
        "hi": make_run("hi", GOOD, vs),
        "hi-Latn": make_run("hi-Latn", GOOD, vs),
        "mr": make_run("mr", GOOD, vs),
        # bn: no results file at all; gu: one question missing
        "gu": make_run("gu", GOOD, vs),
    }
    blk = next(b for b in runs["ml"]["questions"][0]["run_b"]["blocks"] if b["type"] == "verse")
    blk["card"]["translation"] = blk["card"]["translation"].replace("anger", "angers", 1)
    runs["gu"]["questions"] = runs["gu"]["questions"][:2]
    res = score_ml.score_all(en, runs, KEY, vs, IDS)
    return {x["language"]: x for x in res["languages"]} | {"_res": res}


def test_english_baseline(result):
    assert result["_res"]["english"]["recall"] == 1.0


def test_passing_language(result):
    for code in ("ta", "hi", "hi-Latn", "mr"):
        x = result[code]
        assert x["ready"], (code, x["reasons"])
        assert x["grounding_failures"] == 0 and x["recall"] == 1.0
        assert x["correct_language"] == "3/3"
        assert x["cards_checked"] == 3


def test_failing_recall(result):
    x = result["te"]
    assert not x["ready"]
    # syn-topic cites 2.62 as a card and 2.63 through the inline quote (score.py counts quotes): 1.0; syn-life: 0
    assert x["recall"] == 0.5 and x["recall_delta"] == -0.5
    assert any("recall" in r for r in x["reasons"])
    assert x["grounding_failures"] == 0 and x["correct_language"] == "3/3"


def test_wrong_language(result):
    x = result["kn"]
    assert not x["ready"]
    assert x["wrong_language"] == IDS
    assert any("not in kn" in r for r in x["reasons"])
    probs = x["questions"][0]["language"]["problems"]
    assert any("detected as en" in p for p in probs)


def test_tampered_card_is_grounding_failure(result):
    x = result["ml"]
    assert not x["ready"]
    assert x["card_failures"] == 1 and x["grounding_failures"] == 1
    f = x["failures"]["cards"][0]
    assert f["check"] == "card_translation" and f["verse"] == "2.62" and f["qid"] == "syn-topic"


def test_missing_language_and_missing_question_never_hidden(result):
    assert not result["bn"]["ready"] and "no results file" in result["bn"]["reasons"][0]
    assert not result["gu"]["ready"] and result["gu"]["missing"] == ["syn-na"]
    res = result["_res"]
    assert [x["language"] for x in res["languages"]] == list(score_ml.ML_LANGUAGES)
    md = score_ml.markdown(res)
    for code in score_ml.ML_LANGUAGES:
        assert f"| {code} |" in md
    for code in ("te", "kn", "ml", "bn", "gu"):
        assert f"| {code} | **NOT READY** |" in md
    assert "| ta | ready |" in md


def test_user_script_card_checks(vs):
    good = H.card("2.47", "ta", "x", vs)
    assert score_ml.card_failures(good, vs, "ta") == []
    bad = copy.deepcopy(good)
    bad["user_script"]["text"] = bad["user_script"]["text"].replace("க", "க்", 1)
    assert [f["check"] for f in score_ml.card_failures(bad, vs, "ta")] == ["card_user_script"]
    hi_card = H.card("2.47", "hi", "x", vs)
    assert score_ml.card_failures(hi_card, vs, "hi") == []
    hi_card["user_script"] = good["user_script"]
    assert [f["check"] for f in score_ml.card_failures(hi_card, vs, "hi")] == ["card_user_script"]
    for field in ("sanskrit", "iast", "translator", "speaker"):
        c = copy.deepcopy(good)
        c[field] = c[field] + " "
        assert [f["check"] for f in score_ml.card_failures(c, vs, "ta")] == [f"card_{field}"]


def test_user_script_matches_interface():
    import pipeline.interface as iface
    assert score_ml.USER_SCRIPT == iface.USER_SCRIPT


def test_verse_text_in_user_script_prose_is_caught(vs):
    from indic_transliteration import sanscript
    ta_verse = sanscript.transliterate(vs["2.47"]["sanskrit"], sanscript.DEVANAGARI, "tamil")
    run = make_run("ta", GOOD, vs)
    blocks = run["questions"][0]["run_b"]["blocks"]
    blocks[-1]["markdown"] += "\n" + ta_verse.split("\n")[0] + "\n"
    en = make_run("en", GOOD, vs)
    res = score_ml.score_all(en, {"ta": run}, KEY, vs, IDS)
    ta = next(x for x in res["languages"] if x["language"] == "ta")
    assert ta["user_script_text_failures"] >= 1 and not ta["ready"]


def test_score_py_grounding_failure_counts(vs):
    run = make_run("ta", GOOD, vs)
    rb = run["questions"][0]["run_b"]
    rb["answer"] += "\n{{quote:2.47|this text is not in the verse at all}}\n"
    rb["blocks"] = []  # fall back to the placeholder answer
    en = make_run("en", GOOD, vs)
    res = score_ml.score_all(en, {"ta": run}, KEY, vs, IDS)
    ta = next(x for x in res["languages"] if x["language"] == "ta")
    assert ta["grounding_failures_score_py"] >= 1 and not ta["ready"]


def test_cli_writes_json_and_markdown(tmp_path, vs):
    en = tmp_path / "en.json"
    en.write_text(json.dumps(make_run("en", GOOD, vs), ensure_ascii=False))
    d = tmp_path / "ml"
    d.mkdir()
    (d / "run-ta.json").write_text(json.dumps(make_run("ta", GOOD, vs), ensure_ascii=False))
    key = tmp_path / "key.json"
    key.write_text(json.dumps(KEY))
    out_j, out_m = tmp_path / "s.json", tmp_path / "s.md"
    rc = score_ml.main(["--en", str(en), "--runs-dir", str(d), "--key", str(key), "--ids", ",".join(IDS),
                        "--out-json", str(out_j), "--out-md", str(out_m)])
    assert rc == 1  # other languages have no results -> not ready
    res = json.loads(out_j.read_text())
    assert res["inputs"]["runs"] == {"ta": str(d / "run-ta.json")}
    assert res["selection"] == IDS
    ta = next(x for x in res["languages"] if x["language"] == "ta")
    assert ta["ready"] and ta["recall"] == 1.0
    assert "NOT READY" in out_m.read_text()


def test_load_key_reads_eval_key_branch():
    key = score_ml.load_key()
    assert len(key) == 50 and all("must_have" in k for k in key)
