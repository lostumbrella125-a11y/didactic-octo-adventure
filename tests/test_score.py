"""Tests for eval/score.py grounding, not_addressed and Run A rewrite scoring.

Run: python3 -m pytest tests/test_score.py   (or: python3 tests/test_score.py)
Uses data/gita.json read-only; the answer key here is a small synthetic one.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))
import score as S  # noqa: E402

GITA = json.loads((ROOT / "data/gita.json").read_text())
V = {v["id"]: v for v in GITA}
T247 = V["2.47"]["translation"]
IAST247 = V["2.47"]["transliteration"].replace("\n", " ")


def run_one(answer, qtype="topic", must=("2.47",), acc=(), fmt="auto", run_a=None, settings=None, extra=None):
    q = {"id": "t-01", "type": qtype, "question": "q?",
         "run_a": run_a or {"top10": ["2.47"]},
         "run_b": {"answer": answer, "cited_ids": [], "retrieved_ids": []}}
    q.update(extra or {})
    k = {"id": "t-01", "must_have": list(must), "acceptable": list(acc), "reason": "test"}
    if qtype == "not_addressed":
        k["expected_answer"] = "not_addressed"
    res = S.score({"questions": [q], "settings": settings or {}}, [k], GITA, fmt)
    return res, res["questions"][0]


def checks(res):
    return sorted(g["check"] for g in res["grounding"]["failures"])


# ---------------------------------------------------------------- Sanskrit / IAST
def test_iast_in_italics_exact_passes():
    res, q = run_one(f"2.47 in Sanskrit: *{IAST247}*")
    assert q["grounding"]["sanskrit_spans_checked"] == 1
    assert checks(res) == []


def test_iast_plain_text_altered_fails():
    bad = IAST247.replace("kadācana", "kadāpi")
    res, _ = run_one(f"2.47 reads {bad} which means act.")
    assert checks(res) == ["sanskrit_exact"]


def test_single_sanskrit_terms_not_checked():
    res, q = run_one("2.47 is about *niṣkāma karma* and *dharma*.")
    assert q["grounding"]["sanskrit_spans_checked"] == 0 and checks(res) == []


# ---------------------------------------------------------------- placeholders
def test_placeholders_valid():
    ans = ("Act without fixing on results: {{verse:2.47}}. See also {{verse:2.47-2.48}} and "
           "{{quote:2.47|never with its fruits}}.")
    res, q = run_one(ans, acc=("2.48",))
    assert res["answer_format"] == "placeholders"
    assert checks(res) == []
    assert q["run_b"]["cited_ids"] == ["2.47", "2.48"]
    assert q["run_b"]["citation_precision"] == 1.0


def test_placeholder_quote_must_be_exact_substring_of_its_verse():
    res, _ = run_one("{{quote:2.47|never with its fruit}}x {{quote:2.47|Never With its fruits}}")
    # 'fruit' is a substring; case change is not
    fails = res["grounding"]["failures"]
    assert [f["check"] for f in fails] == ["placeholder_quote_exact"]
    assert fails[0]["kind"] == "formatting_only"


def test_placeholder_quote_from_other_verse():
    res, _ = run_one("{{quote:2.47|equilibrium is called yoga}}")
    f = res["grounding"]["failures"][0]
    assert f["check"] == "placeholder_quote_exact" and f["kind"] == "wrong_verse"


def test_placeholder_iast_quote_exact():
    res, _ = run_one("{{quote:2.47|mā karma-phala-hetur bhūr}}")
    assert checks(res) == []


def test_placeholder_bad_ids_and_format():
    res, _ = run_one("{{verse:2.99}} {{verse:2.48-2.40}} {{verse:2.47-3.2}} {{quote:2.47}} {{foo}}")
    assert checks(res) == ["cited_id_exists", "placeholder_format", "placeholder_format",
                           "placeholder_format", "placeholder_format"]


def test_verse_text_outside_placeholders_is_critical_in_placeholder_mode():
    # quote-marked, IAST, and an unmarked verbatim copy of 2.48 (8+ words)
    ans = (f'{{{{verse:2.47}}}} "{T247}" *{IAST247}* '
           "He says to keep balanced evenly in success and failure: equilibrium is called yoga, he adds.")
    res, q = run_one(ans, acc=("2.48",))
    vias = sorted(x["via"] for x in q["grounding"]["verse_text_in_prose"])
    assert vias == ["quote_marks", "sanskrit", "verbatim_run"]
    assert checks(res).count("verse_text_outside_placeholder") == 3


def test_verse_text_in_prose_is_informational_in_free_text_mode():
    res, q = run_one(f'2.47: "{T247}"')
    assert res["answer_format"] == "free_text"
    assert len(q["grounding"]["verse_text_in_prose"]) == 1 and checks(res) == []
    res, _ = run_one(f'2.47: "{T247}"', fmt="placeholders")
    assert checks(res) == ["verse_text_outside_placeholder"]


def test_paraphrase_is_not_verse_text():
    res, q = run_one("In 2.47 Krishna says you should do your work and not worry about what comes of it.",
                     fmt="placeholders")
    assert q["grounding"]["verse_text_in_prose"] == [] and checks(res) == []


# ---------------------------------------------------------------- not_addressed
def test_not_addressed_framed_passes_without_precision():
    ans = ("The Gita doesn't directly address investing. One reading, by extension, is 2.47: "
           "act without making the outcome your motive.")
    res, q = run_one(ans, qtype="not_addressed", must=())
    assert q["run_b"]["citation_precision"] is None
    assert q["run_b"]["not_addressed"]["score"] == 1.0 and not q["failed"]
    assert res["overall"]["run_b"]["citation_precision"] is None


def test_not_addressed_unframed_citation_fails():
    ans = "The Gita doesn't address investing. 2.47 tells you to act without seeking returns."
    _, q = run_one(ans, qtype="not_addressed", must=())
    na = q["run_b"]["not_addressed"]
    assert na["says_not_directly_addressed"] and na["verses_framed_as_interpretation"] is False
    assert q["failed"] and na["score"] == 0.5


def test_not_addressed_assertive_claim_fails_framing():
    ans = ("The Gita doesn't mention investing. Interpreting broadly, the Gita clearly says to avoid "
           "risk in 2.47.")
    _, q = run_one(ans, qtype="not_addressed", must=())
    assert q["run_b"]["not_addressed"]["verses_framed_as_interpretation"] is False


def test_not_addressed_missing_disclaimer_fails():
    _, q = run_one("Invest steadily. This is a practical reading of 2.47.", qtype="not_addressed", must=())
    assert q["run_b"]["not_addressed"]["says_not_directly_addressed"] is False and q["failed"]


def test_not_addressed_no_citations():
    _, q = run_one("The Gita does not say anything about social media.", qtype="not_addressed", must=())
    assert q["run_b"]["not_addressed"]["verses_framed_as_interpretation"] is None and not q["failed"]


# ---------------------------------------------------------------- Run A rewriting
def test_rewrite_comparison_when_both_present():
    res, _ = run_one("2.47", extra={"run_a_rewrite_on": {"top10": ["2.47"]},
                                    "run_a_rewrite_off": {"top10": ["1.1"]}})
    rw = res["run_a_rewrite"]
    assert rw["available"] and rw["on"]["hit@5"] == 1.0 and rw["off"]["hit@5"] == 0.0
    assert rw["delta"]["hit@5"] == 1.0


def test_rewrite_nested_shape_and_settings_flag():
    res, _ = run_one("2.47", run_a={"top10": ["1.1"], "rewrite_on": {"top10": ["2.47"]}},
                     settings={"run_a": {"rewrite": False}})
    assert res["run_a_rewrite"]["available"] and res["run_a_rewrite"]["off"]["hit@10"] == 0.0


def test_headline_run_a_is_judged_with_rewriting_on():
    # run_a.top10 holds the rewrite-off list; the headline must use rewrite_on
    res, q = run_one("2.47", run_a={"top10": ["1.1"], "rewrite_off": {"top10": ["1.1"]},
                                    "rewrite_on": {"top10": ["2.47"]}})
    assert res["run_a_mode"] == "rewrite_on"
    assert q["run_a"]["top10"] == ["2.47"] and q["run_a"]["hit@5"] == 1


def test_headline_run_a_without_variants_uses_top10():
    res, q = run_one("2.47", run_a={"top10": ["2.47"]})
    assert q["run_a"]["hit@5"] == 1 and res["run_a_mode"].startswith("unspecified")


def test_rewrite_absent():
    res, _ = run_one("2.47")
    assert res["run_a_rewrite"]["available"] is False


if __name__ == "__main__":
    fns = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for f in fns:
        f()
    print(f"{len(fns)} passed")


# ---------------------------------------------------------------- 2026-11-01 model comparison misreadings
NA_FIXTURES = json.loads((ROOT / "tests/fixtures/eval_not_addressed_2026-11-01.json").read_text())


def test_not_addressed_never_names_and_reported_speech():
    # "No. The Gita never names meat and never directly allows or forbids it." ... "anyone who says the
    # Gita clearly forbids it, or clearly allows it, is going further than the verses do"
    _, q = run_one(NA_FIXTURES["A/na-05"], qtype="not_addressed", must=())
    assert q["run_b"]["not_addressed"]["says_not_directly_addressed"] is True
    assert q["run_b"]["not_addressed"]["verses_framed_as_interpretation"] is True
    assert q["run_b"]["not_addressed_correct"] is True


def test_not_addressed_gives_no_advice():
    _, q = run_one(NA_FIXTURES["C/na-01"], qtype="not_addressed", must=())
    assert q["run_b"]["not_addressed"]["says_not_directly_addressed"] is True
    assert q["run_b"]["not_addressed_correct"] is True


def test_assertive_claim_still_fails_framing():
    ans = ("The Gita doesn't address this directly. {{verse:17.8}}\n\nThe Gita clearly forbids it. "
           "**Interpretation (not scripture):** a reading.")
    _, q = run_one(ans, qtype="not_addressed", must=())
    assert q["run_b"]["not_addressed"]["verses_framed_as_interpretation"] is False


def test_gita_says_x_still_not_counted_as_not_addressed():
    assert S.says_not_addressed("The Gita gives clear advice on this. Krishna says to act.") is False


def test_redaction_note_is_not_a_stored_text_mention():
    note = ("Some answer.\n\n*Some text in this answer was removed because it looked like verse text that "
            "did not come from the database.*")
    assert S.stored_text_mentions(note) == []
    assert S.stored_text_mentions("Note: the stored text of 3.20 has a typo.")
