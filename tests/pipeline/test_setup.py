"""create_pipeline / config, FakePipeline, direct-lookup detection, query rewriting in English with
conversation context, and the lean result shapes."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from pipeline_helpers import ask, check_contract, done

from gita_search import GitaSearch
from gita_search.rewrite import SYSTEM_PROMPT as REWRITE_PROMPT
from gita_search.rewrite import ClaudeRewriter, rewrite_message
from pipeline import create_pipeline
from pipeline.config import PipelineConfig
from pipeline.direct import detect
from pipeline.fake import FakePipeline
from pipeline.interface import LANGUAGES, PipelineError, Profile


def test_config_from_env():
    cfg = PipelineConfig.from_env({"GITA_AGENT_BACKEND": "CLI", "GITA_AGENT_MODEL": "claude-sonnet-5-5",
                                   "PIPELINE_TIMEOUT_S": "45", "GITA_DB_PATH": "data/gita.sqlite",
                                   "GITA_REWRITE": "0", "HISTORY_TURNS": "4"})
    assert (cfg.backend, cfg.model, cfg.timeout_s, cfg.rewrite, cfg.history_turns) == \
        ("cli", "claude-sonnet-5-5", 45.0, False, 4)
    assert cfg.db_path.endswith("data/gita.sqlite")
    d = PipelineConfig.from_env({})
    assert (d.backend, d.model, d.timeout_s, d.rewrite) == ("api", "claude-opus-5-5", 120.0, None)
    assert d.direct_model == ""
    assert PipelineConfig.from_env({"GITA_DIRECT_MODEL": "claude-haiku-5-5"}).direct_model == "claude-haiku-5-5"


def test_create_pipeline_backends(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from pipeline.api_backend import ApiBackend
    from pipeline.cli_backend import CliBackend
    from pipeline.core import GitaPipeline
    p = create_pipeline({"backend": "api"})
    assert isinstance(p, GitaPipeline) and isinstance(p.backend, ApiBackend)  # no network, no key needed
    assert isinstance(create_pipeline({"backend": "cli"}).backend, CliBackend)
    assert isinstance(create_pipeline({"backend": "fake"}), FakePipeline)
    monkeypatch.setenv("GITA_AGENT_BACKEND", "fake")
    assert isinstance(create_pipeline(), FakePipeline)
    with pytest.raises(ValueError):
        create_pipeline({"backend": "nope"})


def test_missing_credentials_is_service_unavailable(monkeypatch):
    """With no credentials the SDK raises before any network call; the user gets a safe 503-style error."""
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", "/nonexistent-gita-test")
    monkeypatch.setenv("HOME", "/nonexistent-gita-test")
    pipe = create_pipeline({"backend": "api", "rewrite": False})
    ev = ask(pipe, "How do I deal with anger?")
    check_contract(ev)
    err = ev[-1]
    assert isinstance(err, PipelineError) and err.code == "service_unavailable"
    assert "authentication" not in err.message.lower()


@pytest.mark.parametrize("language", LANGUAGES)
def test_fake_pipeline_is_contract_valid(language, store):
    ev = list(FakePipeline().stream(
        __import__("pipeline.interface", fromlist=["AnswerRequest"]).AnswerRequest(
            question="How do I focus?", profile=Profile(language=language))))
    check_contract(ev, language)
    d = done(ev)
    cards = [b["card"] for b in d.blocks if b["type"] == "verse"]
    assert [c["id"] for c in cards] == ["2.47", "2.48"]
    assert all(c["translation"] == store.get_id(c["id"]).translation for c in cards)
    assert d.language == language


def test_fake_pipeline_failure_mode():
    from pipeline.interface import AnswerRequest
    ev = list(FakePipeline(fail_with="service_unavailable").stream(AnswerRequest("q", Profile())))
    check_contract(ev)
    assert ev[-1].code == "service_unavailable"


@pytest.mark.parametrize("q,expected", [
    ("2.47", ["2.47"]), ("BG 2.47", ["2.47"]), ("chapter 4 verse 7", ["4.7"]), ("Gita 18.66", ["18.66"]),
    ("गीता 2.47", ["2.47"]), ("2.62-2.63", ["2.62-63"]), ("अध्याय 2 श्लोक 47", ["2.47"]),
    ("அத்தியாயம் 2 ஸ்லோகம் 47", ["2.47"]), ("గీత 2.47", ["2.47"]), ("ગીતા ૨.૪૭", ["2.47"]),
    ("What is the meaning of BG 2.47?", ["2.47"]), ("gita 2.47 का अर्थ बताइए", ["2.47"]),
    ("what does 2.47 say about anger?", None), ("How do I deal with anger?", None), ("2.99", None),
    ("18.1-18.40", None), ("chapter 2", None), ("2.47 and my exams", None),
])
def test_direct_lookup_detection(q, expected, store):
    refs = detect(q, store)
    assert (None if refs is None else [str(r) for r in refs]) == expected


def test_rewriter_writes_english_and_gets_context():
    assert "Always write the queries in English" in REWRITE_PROMPT
    assert "what did she say next" in REWRITE_PROMPT
    msgs = SimpleNamespace(kwargs=None)

    def create(**kw):
        msgs.kwargs = kw
        return SimpleNamespace(stop_reason="end_turn", model="claude-opus-5-5",
                               usage=SimpleNamespace(input_tokens=5, output_tokens=3),
                               content=[SimpleNamespace(type="text", text=json.dumps({"queries": ["q one"]}))])

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    seen = []
    rw = ClaudeRewriter(client=client)
    assert rw("क्रोध कैसे छोड़ें?", context=["User: my sister is angry"], on_usage=seen.append) == ["q one"]
    content = msgs.kwargs["messages"][0]["content"]
    assert "Conversation so far" in content and "my sister is angry" in content
    assert content.endswith("Situation: क्रोध कैसे छोड़ें?")
    assert seen and seen[0]["tokens"]["input_tokens"] == 5
    assert rewrite_message("x") == "Situation: x"
    # GitaSearch passes context only when there is some (plain str -> list rewriters keep working)
    g = GitaSearch(rewrite=True)
    got = []
    g.plan("anger at home", rewriter=lambda q: got.append(q) or ["wrath"])
    g.plan("anger at home", rewriter=lambda q, context=None: got.append(context) or ["wrath"],
           context=["User: hi"])
    assert got == ["anger at home", ["User: hi"]]
