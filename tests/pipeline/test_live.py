"""The required backend tests against a real model (deselected by default; run with
`python3 -m pytest -m live tests/pipeline/test_live.py`).

Backend: `api` when ANTHROPIC_API_KEY is set, else `cli` when the `claude` CLI is installed
(GITA_AGENT_BACKEND overrides). These cost money and take minutes. Each answer's time, cost and
cited verses are printed (`-s`) and appended to $GITA_LIVE_LOG if set.
"""

from __future__ import annotations

import json
import os
import re
import shutil

import pytest
from pipeline_helpers import check_contract

from pipeline import create_pipeline
from pipeline.interface import AnswerRequest, Done, Profile, Turn

pytestmark = pytest.mark.live


def _backend() -> str | None:
    if os.environ.get("GITA_AGENT_BACKEND"):
        return os.environ["GITA_AGENT_BACKEND"]
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "api"
    if shutil.which("claude"):
        return "cli"
    return None


@pytest.fixture(scope="module")
def pipe():
    backend = _backend()
    if backend is None:
        pytest.skip("no ANTHROPIC_API_KEY and no claude CLI")
    timeout = float(os.environ.get("PIPELINE_TIMEOUT_S") or (600 if backend == "cli" else 180))
    return create_pipeline({"backend": backend, "timeout_s": timeout})


def run(pipe, question, profile=None, history=None, label=""):
    profile = profile or Profile()
    events = list(pipe.stream(AnswerRequest(question=question, profile=profile, history=history or [])))
    check_contract(events, profile.language)
    d = events[-1]
    assert isinstance(d, Done), d
    m = d.metrics
    rec = {"label": label, "question": question, "cited": d.cited, "seconds": m["seconds"],
           "cost_usd": m["cost_usd"], "tokens": m["tokens"], "tool_rounds": m["tool_rounds"],
           "attempts": m["attempts"], "redacted": m["redacted"], "direct_lookup": m["direct_lookup"],
           "backend": m.get("backend"), "text": d.text}
    print("\nLIVE", json.dumps(rec, ensure_ascii=False))
    if os.environ.get("GITA_LIVE_LOG"):
        with open(os.environ["GITA_LIVE_LOG"], "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    assert not m["redacted"], "the answer needed redaction"
    return d


def interpretation(d: Done) -> str:
    return "".join(b["markdown"] for b in d.blocks if b.get("section") == "interpretation")


def _next_ids(ids):
    out = set()
    for i in ids:
        c, v = i.split(".")
        out |= {f"{c}.{int(v) + k}" for k in (1, 2)}
    return out


def test_live_she_follow_up(pipe):
    q1 = "My sister keeps comparing herself to her friends and feels worthless. What does the Gita say?"
    d1 = run(pipe, q1, label="she/1")
    assert d1.cited
    q2 = "What should she do when she fails at something?"
    d2 = run(pipe, q2, history=[Turn(q1, d1.answer_placeholder)], label="she/2")
    assert d2.cited
    # "she" was resolved to the sister: the answer talks about her, not about "you"
    assert re.search(r"\b(she|her|sister)\b", d2.text, re.I)


def test_live_explain_that_verse_more_hinglish(pipe):
    prof = Profile(language="hi")
    q1 = "Krodh ke baare mein Krishna kya kehte hain?"
    d1 = run(pipe, q1, prof, label="that-verse-hinglish/1")
    assert d1.cited
    q2 = "Us shlok ko aur samjhaiye."
    d2 = run(pipe, q2, prof, [Turn(q1, d1.answer_placeholder)], label="that-verse-hinglish/2")
    assert set(d2.cited) & set(d1.cited), (d1.cited, d2.cited)
    prose = "".join(b["markdown"] for b in d2.blocks if b["type"] == "text")
    assert not re.search("[ऀ-ॿ]", prose), "Hinglish prose must be in Latin script"


def test_live_what_comes_after_that_verse(pipe):
    q1 = "Which verse says to do your duty without attachment to the results?"
    d1 = run(pipe, q1, label="after-that-verse/1")
    assert d1.cited
    q2 = "What comes right after that verse?"
    d2 = run(pipe, q2, history=[Turn(q1, d1.answer_placeholder)], label="after-that-verse/2")
    assert set(d2.cited) & _next_ids(d1.cited), (d1.cited, d2.cited)


def test_live_same_question_two_profiles(pipe):
    q = "How should I handle stress about results at work?"
    student = Profile(language="en", age_range="18_24", life_stage="student", answer_length="short",
                      about_me="Final-year engineering student preparing for campus placements.")
    retired = Profile(language="en", age_range="65_plus", life_stage="retired", answer_length="detailed",
                      about_me="Retired school teacher; I volunteer at a temple kitchen.")
    ds = run(pipe, q, student, label="profile/student")
    dr = run(pipe, q, retired, label="profile/retired")
    a, b = set(ds.cited), set(dr.cited)
    # verse choice must not follow the profile; allow for sampling noise in a live model
    assert a & b and len(a & b) >= min(len(a), len(b)) / 2, (ds.cited, dr.cited)
    ia, ib = interpretation(ds), interpretation(dr)
    assert ia != ib
    assert len(ia) < len(ib), "short vs detailed answer_length"
