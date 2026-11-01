"""The data validator (scripts/validate.py) catches the errors fixed in data/FIXES.md, second pass."""

import copy
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "gita"))

import validate  # noqa: E402

BESANT = os.path.join(ROOT, "sources", "raw", "besant")


@pytest.fixture(scope="module")
def recs():
    with open(os.path.join(ROOT, "data", "gita.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def corr():
    with open(os.path.join(ROOT, "data", "corrections.json"), encoding="utf-8") as f:
        return json.load(f)


def _with(recs, vid, field, old, new):
    out = copy.deepcopy(recs)
    r = next(x for x in out if x["id"] == vid)
    assert old in r[field]
    r[field] = r[field].replace(old, new)
    return out


def test_current_data_is_clean(recs, corr):
    assert validate.sic_errors(recs, BESANT, corr["sic_not_applied"]) == []
    assert validate.hyphen_errors(recs, corr["reviewed_hyphens"]) == []
    assert {a["category"] for a in corr["accepted_mismatches"]} <= validate.SAME_WORDS


@pytest.mark.parametrize("vid,fixed,printed", [
    ("2.3", "त्यक्त्वोत्तिष्ठ", "त्यक्त्वोत्तिष्ट"),
    ("2.64", "रागद्वेषवियुक्तैस्तु", "रागद्वेषवियुक्तैस्तुं"),  # suggestion is a prefix of the misprint
    ("4.6", "स्वामधिष्ठाय", "स्वामधिष्टाय"),
])
def test_sic_reading_is_flagged(recs, corr, vid, fixed, printed):
    bad = _with(recs, vid, "sanskrit", fixed, printed)
    errs = validate.sic_errors(bad, BESANT, corr["sic_not_applied"])
    assert any(e.startswith(f"{vid}:") for e in errs)


def test_line_break_hyphen_is_flagged(recs, corr):
    bad = _with(recs, "12.14", "translation", "the self controlled", "the self-controlled")
    errs = validate.hyphen_errors(bad, corr["reviewed_hyphens"])
    assert len(errs) == 1 and errs[0].startswith("12.14:")


def test_mid_line_hyphen_is_not_flagged(recs, corr):
    # 6.36 "the Self-controlled" is printed mid-line with the hyphen: not ambiguous
    assert not any(e.startswith("6.36:") for e in validate.hyphen_errors(recs, corr["reviewed_hyphens"]))


@pytest.mark.parametrize("vid,field,fixed,wrong", [
    ("1.8", "transliteration", "saumadattis tathaiva ca", "saumadattir jayadrathaḥ"),
    ("11.32", "transliteration", "tvāṃ na", "tvā na"),
    ("12.14", "transliteration", "yo me bhaktaḥ", "yo mad-bhaktaḥ"),
    ("16.9", "sanskrit", "एतां", "एतव"),
])
def test_transliteration_must_match_devanagari(recs, vid, field, fixed, wrong):
    r = next(x for x in _with(recs, vid, field, fixed, wrong) if x["id"] == vid)
    conv, _ = validate.iast_of(r["sanskrit"])
    assert validate.fold(conv) != validate.fold(r["transliteration"])
