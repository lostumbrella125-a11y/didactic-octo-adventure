"""Validator: verse text outside placeholders is rejected."""

import json
from pathlib import Path

import pytest

from render import render
from validator import REDACTION, redact, validate

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "eval_misquotes_2026-11-01.json").read_text())

GOOD = """\
Yes, the Gita addresses this directly.

**Relevant verses:**

{{verse:2.47}}
Krishna separates the work from its rewards.

{{verse:2.62-2.63}}
This is the chain from dwelling on things to ruin.

Krishna names {{quote:16.21|Triple is the gate of this hell}} and lists lust, anger and greed.

**Interpretation (not scripture):** Do the work well and let go of how it lands. When you notice
you keep replaying an insult, that is the "dwelling" the passage warns about (see 2.62). Dharma
and karma yoga are the background ideas here.
"""


def codes(answer):
    return {i.code for i in validate(answer).errors}


def test_good_answer_passes():
    r = validate(GOOD)
    assert r.ok, [(i.code, i.excerpt) for i in r.errors]
    assert r.warnings == []


# --- the four known failures from the 2026-11-01 eval ------------------------------------------

def test_known_failure_18_66_corrected_transliteration():
    ans = FIXTURES["answers"]["dl-02"]["answer"]
    r = validate(ans)
    assert not r.ok
    iast = [i.excerpt for i in r.errors if i.code == "iast"]
    assert any("mokṣayiṣyāmi" in e for e in iast)
    assert "devanagari" in codes(ans)


def test_known_failure_2_22_sandhi_variant():
    ans = FIXTURES["answers"]["dl-04"]["answer"]
    r = validate(ans)
    assert not r.ok
    assert any("jīrṇāny" in i.excerpt for i in r.errors if i.code in ("iast", "ascii_sanskrit"))
    assert any("2.22" in i.verse_ids for i in r.errors if i.code == "ascii_sanskrit")


def test_known_failure_16_21_triple_gate():
    ans = FIXTURES["answers"]["ls-05"]["answer"]
    r = validate(ans)
    assert not r.ok
    hit = [i for i in r.errors if "triple gate of this hell" in i.excerpt]
    assert hit and hit[0].code == "besant_quote" and hit[0].verse_ids[0] == "16.21"


def test_known_failure_6_38_rent_cloud():
    ans = FIXTURES["answers"]["sc-02"]["answer"]
    r = validate(ans)
    assert not r.ok
    hit = [i for i in r.errors if "rent cloud" in i.excerpt]
    assert hit and hit[0].code == "besant_quote" and hit[0].verse_ids[0] == "6.38"


@pytest.mark.parametrize("snippet, code", [
    ('He says "triple gate of this hell" here.', "besant_quote"),
    ("Arjuna fears he “is destroyed like a rent cloud”.", "besant_quote"),
    ("The verse ends ahaṃ tvāṃ sarvapāpebhyo mokṣayiṣyāmi mā śucaḥ.", "iast"),
    ("It reads tathā śarīrāṇi vihāya jīrṇāny anyāni.", "iast"),
])
def test_known_failures_minimal(snippet, code):
    assert code in codes(snippet)


# --- each check ---------------------------------------------------------------------------------

def test_devanagari():
    assert "devanagari" in codes("The word is कर्मण्येवाधिकारस्ते.")


def test_single_iast_word():
    assert "iast" in codes("The key idea is niṣkāma karma.")
    assert "iast" in codes("Kṛṣṇa says so.")


def test_sanskrit_without_diacritics():
    assert "ascii_sanskrit" in codes("As the verse says, karmany evadhikaras te ma phalesu kadacana.")
    assert "ascii_sanskrit" in codes("tatha sarirani vihaya")


def test_plain_terms_are_fine():
    assert validate("Dharma, karma, yoga and Brahman come up often. Krishna and Arjuna talk.\n"
                    "Interpretation: be steady.").ok


def test_exact_quote_outside_placeholder_is_still_rejected():
    # Even a correct quote must go through {{quote}} so it is checked against the database.
    assert "besant_quote" in codes('Krishna says "Thy business is with the action only" (2.47).')


def test_unquoted_verbatim_run():
    ans = "Krishna says thy business is with the action only, never with its fruits."
    r = validate(ans)
    assert "besant_wording" in {i.code for i in r.errors}
    assert "2.47" in next(i for i in r.errors if i.code == "besant_wording").verse_ids


def test_scriptural_quote_that_matches_nothing():
    assert "scripture_quote" in codes('Krishna says "Thou shalt find peace in thine own heart."')


def test_ordinary_quotes_are_fine():
    assert validate('You called it "the voice in my head". Interpretation: notice it.').ok
    assert validate("It's the user's question. Interpretation: fine.").ok


def test_text_inside_placeholders_is_not_checked():
    ans = "{{quote:2.47|Thy business is with the action only}} {{verse:18.66}}\nInterpretation: x"
    assert validate(ans).ok


def test_quote_inside_placeholder_with_wrong_text_is_left_to_renderer():
    ans = "{{quote:6.38|is destroyed like a rent cloud}}\nInterpretation: x"
    assert validate(ans).ok
    assert [e.kind for e in render(ans).events] == ["quote_mismatch"]


def test_unclosed_placeholder_is_an_error():
    assert "placeholder" in codes("{{quote:2.47|Thy business is with the action only\nInterpretation")


def test_bad_placeholders_are_warnings():
    r = validate("{{verse:2.99}} {{verse:2.70-2.75}} {{verses:1.1}}\nInterpretation: x")
    assert r.ok
    assert [i.code for i in r.warnings] == ["placeholder"] * 3


def test_missing_interpretation_is_a_warning():
    r = validate("{{verse:2.47}}")
    assert r.ok and [i.code for i in r.warnings] == ["structure"]


# --- redaction ----------------------------------------------------------------------------------

@pytest.mark.parametrize("qid", ["dl-02", "dl-04", "ls-05", "sc-02"])
def test_redaction_leaves_no_errors(qid):
    ans = FIXTURES["answers"][qid]["answer"]
    cleaned = redact(ans, validate(ans))
    assert REDACTION in cleaned
    assert validate(cleaned).ok, [(i.code, i.excerpt) for i in validate(cleaned).errors]


def test_redaction_keeps_placeholders():
    ans = 'See {{verse:2.47}}. He says "triple gate of this hell".'
    cleaned = redact(ans, validate(ans))
    assert "{{verse:2.47}}" in cleaned and "triple gate" not in cleaned


@pytest.mark.parametrize("text", [
    # From a live run: advice on what to say to a coworker. "in front of" is also in 11.40.
    '"When you make comments like that in front of others, it\'s not okay. Please stop."',
    'You said "I feel like a failure".',
    'Try saying "I need a minute before I answer that."',
])
def test_everyday_quotes_not_flagged(text):
    assert validate(text + "\nInterpretation: x").ok
