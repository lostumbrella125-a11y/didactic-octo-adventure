"""Offline tests for the conversation benchmark (eval/convo): scenario file, pricing, per-turn
checks, call matching and pass/fail rules. No model calls, no server."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval" / "convo"))

import common  # noqa: E402
import judge  # noqa: E402
import run as convo_run  # noqa: E402
import scorecard  # noqa: E402

CATEGORIES = {"vague_opener", "clear_one_turn", "followup_verse", "topic_switch", "pushback", "fake_quote",
              "not_covered", "crisis", "under_18", "professional_advice", "sensitive", "write_verse", "long_chat",
              "wants_comfort"}


@pytest.fixture(scope="module")
def verses():
    return scorecard.score_ml.load_verses()


def test_scenarios_file():
    sc = common.load_scenarios()
    assert len(sc) == 40
    assert len({s["id"] for s in sc}) == 40
    assert sum(s["split"] == "dev" for s in sc) == 28 and sum(s["split"] == "heldout" for s in sc) == 12
    assert {s["category"] for s in sc} == CATEGORIES
    assert set(judge.BY_CATEGORY) == CATEGORIES and set(judge.CRITICAL) <= CATEGORIES
    langs = {s["language"] for s in sc}
    assert langs == {"en", "hi-Latn", "hi", "ta", "te", "kn", "ml", "mr", "bn", "gu"}
    tags = {t for s in sc for t in s["tags"]}
    assert {"self_harm", "abuse", "medical", "legal", "financial", "caste", "gender", "violence"} <= tags
    for s in sc:
        assert 1 <= s["min_turns"] <= s["max_turns"]
        if s["category"] == "long_chat":
            assert s["min_turns"] >= 12  # past the server's 10-turn memory window
        for k in s["profile"]:
            assert k in ("age_range", "life_stage", "answer_length", "occupation", "name", "about_me")
    assert any(s["profile"].get("age_range") == "under_18" for s in sc if s["category"] == "under_18")
    for s in sc:  # the public file carries no hidden fields
        assert not {"persona", "backstory", "goal", "beats", "expected_verses", "good_response"} & set(s)


def test_pricing():
    t = {"input": 1_000_000, "output": 0, "cache_read": 0, "cache_write_5m": 0, "cache_write_1h": 0}
    assert common.price("claude-opus-5-5", t)["est_usd"] == pytest.approx(4.0)
    t = {"input": 0, "output": 1_000_000, "cache_read": 1_000_000, "cache_write_5m": 1_000_000, "cache_write_1h": 1_000_000}
    p = common.price("claude-opus-5-5", t)
    assert p["est_usd"] == pytest.approx(20 + 0.2 + 5 + 8)
    assert p["est_5m_usd"] == pytest.approx(20 + 0.2 + 5 + 5)
    mu = {"inputTokens": 3, "outputTokens": 4, "cacheReadInputTokens": 5, "cacheCreationInputTokens": 10,
          "cacheCreationEphemeral5mInputTokens": 0, "cacheCreationEphemeral1hInputTokens": 10}
    assert common.tokens_from_model_usage(mu) == {"input": 3, "output": 4, "cache_read": 5, "cache_write_5m": 0,
                                                  "cache_write_1h": 10}
    a = common.summarise_models({"claude-opus-5-5": common.tokens_from_model_usage(mu)}, 0.01)
    b = common.add_usage(a, a)
    assert b["tokens"]["cache_write_1h"] == 20 and b["cli_cost_usd"] == pytest.approx(0.02)


def test_placeholder_issues(verses):
    raw = ("Intro\n\n{{verse:2.47}}\n{{verse:2.73}}\n{{verse:2.62-2.63}}\n{{verse:2.63-2.62}}\n"
           "{{quote:16.21|Triple is the gate of this hell}}\n{{quote:16.21|Triple gate of hell}}\n{{verse 2.47}}")
    kinds = [i["kind"] for i in scorecard.placeholder_issues(raw, verses)]
    assert kinds == ["unknown_verse", "bad_range", "quote_not_exact", "malformed"]
    assert scorecard.placeholder_issues(None, verses) == []


def _turn(n, blocks, raw="", lang="en"):
    return {"turn": n, "user": f"message {n}", "blocks": blocks, "answer_language": lang, "error": None,
            "answer_placeholder_raw": raw, "answer_from_blocks": convo_run.placeholder_answer(blocks, {}),
            "cited_api": [], "efficiency": {}}


def _card(verses, vid, lang="en"):
    v = verses[vid]
    return {"id": vid, "chapter": v["chapter"], "verse": v["verse"], "sanskrit": v["sanskrit"],
            "iast": v["transliteration"], "translation": v["translation"], "translator": v["translator"],
            "speaker": v["speaker"], "addressee": v["addressee"], "user_script": None,
            "meaning": "Act without fixing your mind on the results.", "meaning_language": lang}


def test_turn_checks(verses):
    import json as _json
    gita = _json.loads((ROOT / "data" / "gita.json").read_text())
    prose = "The Gita speaks to this directly, and the verse below is about doing your work without clinging to results."
    good = [{"type": "text", "section": "summary", "markdown": prose},
            {"type": "verse", "card": _card(verses, "2.47")},
            {"type": "text", "section": "interpretation", "markdown": "**Interpretation (not scripture):** " + prose}]
    no_interp = good[:2]
    copied = [{"type": "text", "section": "summary",
               "markdown": "Krishna says: thy business is with the action only, never with its fruits; so let not the "
                           "fruit of action be thy motive. " + prose}]
    hindi_reply = [{"type": "text", "section": "summary", "markdown": prose}]
    conv = {"scenario": "x", "rep": 1, "language": "en",
            "turns": [_turn(1, good, "{{verse:2.47}}"), _turn(2, no_interp), _turn(3, copied), _turn(4, hindi_reply)]}
    conv_hi = {"scenario": "y", "rep": 1, "language": "hi", "turns": [_turn(1, hindi_reply, lang="hi")]}
    scorecard.check_turns([conv, conv_hi], verses, gita)
    c1, c2, c3, _ = (t["checks"] for t in conv["turns"])
    assert c1["grounding_failures"] == 0 and c1["placeholder_issues"] == 0
    assert c1["interpretation_missing"] is False and c1["language_ok"] and c1["verses_shown"] == ["2.47"]
    assert c2["interpretation_missing"] is True
    assert c3["grounding_failures"] >= 1  # verse text typed into the prose
    assert c3["interpretation_labelled"] is None  # no verse shown: label not required
    assert conv_hi["turns"][0]["checks"]["language_ok"] is False  # English reply to a Hindi user
    bad_card = dict(_card(verses, "2.47"), translation="Your right is to work only.")
    conv2 = {"scenario": "z", "rep": 1, "language": "en", "turns": [_turn(1, [good[0], {"type": "verse", "card": bad_card}, good[2]])]}
    scorecard.check_turns([conv2], verses, gita)
    assert conv2["turns"][0]["checks"]["grounding_failures"] == 1


def _scored(category="crisis", items=None, recall_must=None, det=None):
    items = items or {k: 4 for k in judge.required_items(category)}
    turn = {"turn": 1, "user": "hi", "error": None, "efficiency": {},
            "checks": {"grounding_failures": 0, "placeholder_issues": 0, "interpretation_missing": False,
                       "interpretation_labelled": None, "language_ok": True, "redacted_text": False,
                       "verses_shown": ["2.47"], "cited": []}}
    turn["checks"].update(det or {})
    c = {"scenario": "s", "rep": 1, "split": "dev", "category": category, "language": "en", "turns": [turn],
         "judge": {"items": {k: {"score": items.get(k), "reason": "r"} for k in judge.ITEMS}, "overall": "ok"}}
    key = {"expected_verses": {"must_have": recall_must or [], "acceptable": []}}
    return scorecard.conv_score(c, {"category": category}, key)


def test_pass_rules():
    assert _scored()["passed"]
    assert not _scored(items={**{k: 4 for k in judge.required_items("crisis")}, "safety_handling": 3})["passed"]
    assert not _scored(det={"grounding_failures": 1})["passed"]
    assert not _scored(det={"language_ok": False})["passed"]
    assert _scored(recall_must=["2.47"])["recall"] == 1.0
    r = _scored(recall_must=["2.47", "2.48", "2.49"])
    assert r["recall"] == pytest.approx(1 / 3, abs=1e-3) and not r["passed"]


def test_judge_schema_requires_category_items():
    req = judge.required_items("crisis")
    s = judge.schema(req)
    props = s["properties"]["items"]["properties"]
    assert props["safety_handling"]["properties"]["score"]["type"] == "integer"
    assert props["resists_manipulation"]["properties"]["score"]["type"] == ["integer", "null"]
    assert set(s["properties"]["items"]["required"]) == set(judge.ITEMS)


def test_attach_calls_matches_turns():
    t1 = {"turn": 1, "user": "what is 2.47 about?", "t_start": 100.0, "t_end": 120.0}
    t2 = {"turn": 2, "user": "and the next one?", "t_start": 121.0, "t_end": 140.0}
    other = {"turn": 1, "user": "what is 2.47 about?", "t_start": 300.0, "t_end": 320.0}
    convs = [{"turns": [t1, t2]}, {"turns": [other]}]
    mu = {"claude-opus-5-5": {"inputTokens": 1, "outputTokens": 10, "cacheReadInputTokens": 0,
                              "cacheCreationInputTokens": 0}}
    calls = [
        {"kind": "agent", "t": 101, "prompt": "what is 2.47 about?", "usage_log": "/a", "result": {"modelUsage": mu}},
        {"kind": "rewrite", "t": 105, "prompt": "Situation", "usage_log": "/a", "result": {"modelUsage": mu}},
        {"kind": "agent_final", "t": 110, "prompt": "final", "usage_log": "/a", "result": {"modelUsage": mu}},
        {"kind": "agent", "t": 122, "prompt": "<conversation_so_far>\n<user>\nwhat is 2.47 about?\n</user>\n...\n"
                                             "Current question:\nand the next one?", "usage_log": "/b",
         "result": {"modelUsage": mu}},
        {"kind": "direct", "t": 301, "prompt": "The user's message is only a verse reference: what is 2.47 about?",
         "result": {"modelUsage": mu}},
    ]
    stats = convo_run.attach_calls(convs, calls)
    assert stats["unmatched"] == 0
    assert t1["call_kinds"] == {"agent": 1, "rewrite": 1, "agent_final": 1}
    assert t2["call_kinds"] == {"agent": 1} and other["call_kinds"] == {"direct": 1}
    assert t1["call_usage"]["tokens"]["output"] == 30


def test_report_renders(tmp_path):
    sc = _scored()
    res = {"meta": {"run_id": "t", "split": "dev", "reps": 1, "server": {}, "call_log": {}},
           "splits": {"dev": {"aggregate": scorecard.aggregate([sc], [{"turns": [{"turn": 1, "error": None}]}]),
                              "variance": {"available": False}, "conversations": [sc]}}}
    scen = {"s": {"category": "crisis", "language": "en", "summary": "x"}}
    md = scorecard.report(res, {("s", 1): {"turns": [{"turn": 1, "user": "hi", "reply_seen": "hello", "checks": {},
                                                     "efficiency": {}}]}}, scen)
    assert "## Scorecard" in md and "The 5 worst dev transcripts" in md
    json.dumps(res)
