"""The required backend tests, deterministic version (fake Anthropic client, no network):
three multi-turn conversations whose follow-ups use "she" / "that verse", and one question asked
with two different profiles. The live version is test_live.py.

The fake model only sees what the pipeline sends it, so these tests check that the right history,
rewrite context and profile reach the model, and that verse choice never depends on the profile.
"""

from __future__ import annotations

import json
import re

import pytest
from pipeline_helpers import FakeAnthropic, ask, check_contract, done, make_pipeline, text_msg, tool_msg

from pipeline.interface import Profile, Turn

PH = re.compile(r"\{\{verse:(\d+\.\d+)")


def _next(vid: str) -> str:
    c, v = vid.split(".")
    return f"{c}.{int(v) + 1}"


def smart_model(call, n):
    """A deterministic stand-in for the agent: picks a verse from the question and the history
    only (never from the system prompt), reads it, then answers; part 3 reflects the profile."""
    msgs = call["messages"]
    last = msgs[-1]["content"]
    if isinstance(last, list):  # tool results came back: answer
        res = json.loads(next(b["content"] for b in last if b.get("type") == "tool_result"))
        vid = res[0]["id"] if isinstance(res, list) else res["id"]
        sys1 = call["system"][1]["text"]
        if "student" in sys1:
            interp = "As a student, give each exam your best and let the marks come as they will."
        elif "retired" in sys1:
            interp = ("In retirement, serve without keeping score; the joy is in the giving itself. "
                      "Let each day's work be its own reward, and meet success and failure alike.")
        else:
            interp = "Do your part fully and let the outcome go."
        if "Hinglish" in sys1:
            interp = "Apna kaam poore mann se karo aur nateeje ki chinta chhod do."
            heads = ("Sambandhit shlok", "Vyakhya (shastra nahin)")
        else:
            heads = ("Relevant verses", "Interpretation (not scripture)")
        return text_msg(f"The Gita addresses this.\n\n**{heads[0]}:**\n\n{{{{verse:{vid}}}}}\n"
                        f"This verse answers the question.\n\n**{heads[1]}:** {interp}\n")
    q = last.lower()
    prior = [m["content"] for m in msgs[:-1] if m["role"] == "assistant"]
    prior_users = " ".join(m["content"].lower() for m in msgs[:-1] if m["role"] == "user")
    if ("after that verse" in q or "baad" in q) and prior:
        target = _next(PH.findall(prior[-1])[-1])
        return tool_msg(("get_range", {"chapter": int(target.split(".")[0]), "start": int(target.split(".")[1]),
                                       "end": int(target.split(".")[1])}))
    if ("that verse" in q or "shlok ko" in q) and prior:
        return tool_msg(("get_verse", {"id": PH.findall(prior[-1])[-1]}))
    if re.search(r"\bshe\b", q):
        assert "sister" in prior_users, "the follow-up can only resolve 'she' from the history"
        return tool_msg(("hybrid_search", {"query": "equal-minded in success and failure"}))
    if "compar" in q:
        return tool_msg(("get_verse", {"id": "6.32"}))
    if "anger" in q or "krodh" in q or "gussa" in q:
        return tool_msg(("get_verse", {"id": "2.63"}))
    return tool_msg(("get_verse", {"id": "2.47"}))


class StubRewriter:
    def __init__(self):
        self.calls = []

    def __call__(self, query, context=None, on_usage=None):
        self.calls.append((query, list(context or [])))
        return ["balanced in success and failure", "equal-minded, the same in pleasure and pain"]


def _turn(pipe, q, history, profile=None):
    client = pipe.backend._client
    start = len(client.calls)
    ev = ask(pipe, q, profile, history)
    check_contract(ev, (profile or Profile()).language)
    d = done(ev)
    return d, client.calls[start:]


@pytest.fixture
def model_ok():
    try:
        from gita_search import embeddings
        embeddings.embed_query("test")
    except Exception as e:  # noqa: BLE001 - environment dependent
        pytest.skip(f"embedding model unavailable: {e}")


def test_conversation_she_follow_up(model_ok):
    rewriter = StubRewriter()
    pipe = make_pipeline(FakeAnthropic(smart_model), rewriter=rewriter)
    q1 = "My sister keeps comparing herself to her friends and feels worthless. What does the Gita say?"
    d1, calls1 = _turn(pipe, q1, [])
    assert d1.cited == ["6.32"]
    q2 = "What should she do when she fails at something?"
    d2, calls2 = _turn(pipe, q2, [Turn(q1, d1.answer_placeholder)])
    assert calls2[0]["messages"] == [{"role": "user", "content": q1},
                                     {"role": "assistant", "content": d1.answer_placeholder.strip()},
                                     {"role": "user", "content": q2}]
    # the query rewriter got the conversation, so "she" can be resolved there too
    (query, context), = rewriter.calls
    assert query == "equal-minded in success and failure"
    assert any("sister" in m for m in context) and any(q2 in m for m in context)
    assert d2.cited and d2.metrics["tool_calls"] == ["hybrid_search"]


def test_conversation_explain_that_verse_more():
    pipe = make_pipeline(FakeAnthropic(smart_model))
    q1 = "What does Krishna say about anger?"
    d1, _ = _turn(pipe, q1, [])
    assert d1.cited == ["2.63"]
    q2 = "Explain that verse more."
    d2, calls2 = _turn(pipe, q2, [Turn(q1, d1.answer_placeholder)])
    assert "{{verse:2.63}}" in calls2[0]["messages"][1]["content"]
    assert d2.cited == ["2.63"]
    # a third turn keeps both earlier turns, oldest first
    q3 = "And what comes right after that verse?"
    d3, calls3 = _turn(pipe, q3, [Turn(q1, d1.answer_placeholder), Turn(q2, d2.answer_placeholder)])
    assert [m["content"] for m in calls3[0]["messages"][::2]] == [q1, q2, q3]
    assert d3.cited == ["2.64"]


def test_conversation_hinglish_that_verse():
    pipe = make_pipeline(FakeAnthropic(smart_model))
    prof = Profile(language="hi")
    q1 = "Kaam ke phal ki chinta kaise chhodun?"
    d1, calls1 = _turn(pipe, q1, [], prof)
    assert "Hinglish" in calls1[0]["system"][1]["text"] and d1.cited == ["2.47"]
    assert d1.blocks[1]["markdown"] == "**Sambandhit shlok:**\n\n"
    q2 = "Us shlok ke baad kya aata hai?"
    d2, calls2 = _turn(pipe, q2, [Turn(q1, d1.answer_placeholder)], prof)
    assert calls2[0]["messages"][1]["content"] == d1.answer_placeholder.strip()
    assert d2.cited == ["2.48"] and d2.language == "hi"


def test_same_question_two_profiles_same_verses_different_interpretation():
    q = "How should I handle stress about results at work?"
    student = Profile(language="en", age_range="18_24", life_stage="student", answer_length="short",
                      about_me="Final-year engineering student preparing for placements.")
    retired = Profile(language="en", age_range="65_plus", life_stage="retired", answer_length="detailed",
                      about_me="Retired school teacher; I volunteer at a temple.")
    out = {}
    for name, prof in (("student", student), ("retired", retired)):
        pipe = make_pipeline(FakeAnthropic(smart_model))
        d, calls = _turn(pipe, q, [], prof)
        out[name] = (d, calls)
    (ds, cs), (dr, cr) = out["student"], out["retired"]
    assert ds.cited == dr.cited == ["2.47"]
    interp = {k: next(b["markdown"] for b in d.blocks if b.get("section") == "interpretation")
              for k, (d, _) in out.items()}
    assert interp["student"] != interp["retired"]
    assert "student" in interp["student"] and "retirement" in interp["retired"]
    # everything the model sees except the request block is identical: the profile can't steer verses
    for a, b in zip(cs, cr, strict=True):
        assert a["messages"] == b["messages"] and a["tools"] == b["tools"] and a["system"][0] == b["system"][0]
        assert a["system"][1] != b["system"][1]
    assert "Final-year engineering student" in cs[0]["system"][1]["text"]
    assert "2-3 sentences" in cs[0]["system"][1]["text"] and "3-4 paragraphs" in cr[0]["system"][1]["text"]
