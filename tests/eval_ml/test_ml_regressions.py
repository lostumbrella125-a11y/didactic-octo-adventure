"""Regressions from the first multilingual eval run (2026-11-01): scorer misreadings of real answers."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval" / "multilingual"))

import langdetect  # noqa: E402
import score_ml  # noqa: E402

MR_SHORT = [  # meaning lines of mr tp-13 that were detected as Hindi (जो/तो counted as Hindi markers)
    "पहिले लक्षण: मनातील सर्व कामना सोडून जो स्वतःमध्येच समाधानी राहतो, तो स्थितप्रज्ञ होय.",
    "कामना, हाव, 'माझे'पणा आणि अहंकार सोडून जो जगतो, तो शांतीला पोहोचतो.",
]
HI_WITH_JO_TO = [
    "जो व्यक्ति अपने कर्तव्य को करता है, वह शांति पाता है।",
    "अगर वह नहीं आता तो मैं जाऊँगा।",
]


def test_marathi_relative_clauses_are_marathi():
    for t in MR_SHORT:
        assert langdetect.detect(t) == "mr", (t, langdetect.explain(t))


def test_hindi_with_jo_to_is_still_hindi():
    for t in HI_WITH_JO_TO:
        assert langdetect.detect(t) == "hi", (t, langdetect.explain(t))


def _f(quoted, check="sanskrit_exact"):
    return {"check": check, "quoted": quoted, "qid": "x", "severity": "CRITICAL"}


def test_hindi_prose_span_is_reclassified():
    verses = score_ml.load_verses()
    # hi sc-01: Hindi prose "of knowledge and of action", flagged by score.py as a misquote of 18.18
    assert score_ml.is_hindi_prose_false_positive(_f("ज्ञान का और कर्म का"), verses)
    assert score_ml.is_hindi_prose_false_positive(_f("ज्ञान का और कर्म का", "verse_text_outside_placeholder"), verses)


def test_real_sanskrit_in_hindi_answer_stays_a_failure():
    verses = score_ml.load_verses()
    for q in ["कर्मण्येवाधिकारस्ते मा फलेषु कदाचन", "मा कर्मफलहेतुर्भूर्मा ते सङ्गोऽस्त्वकर्मणि",
              verses["18.18"]["sanskrit"].split("।")[0]]:
        assert not score_ml.is_hindi_prose_false_positive(_f(q), verses), q
    # other checks and Latin text are never reclassified
    assert not score_ml.is_hindi_prose_false_positive(_f("karmany evadhikaras te"), verses)
    assert not score_ml.is_hindi_prose_false_positive(_f("ज्ञान का और कर्म का", "quote_mismatch"), verses)
