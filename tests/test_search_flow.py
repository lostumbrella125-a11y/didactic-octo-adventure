"""hybrid_search query flow: reference routing, automatic speaker/chapter filters, and query
rewriting (with a stub rewriter, so no API key or network is needed)."""

import json
from types import SimpleNamespace

import pytest

from gita_search import GitaSearch, InvalidArgumentError, VerseNotFoundError
from gita_search.rewrite import ClaudeRewriter, RewriteError, clean_rewrites

ANGER_REWRITES = [
    "anger and wrath, the gate of hell",
    "speech causing no annoyance, truthful, pleasant and beneficial",
    "duty to family and one's own duty",
    "equal-minded in pleasure and pain, friend and foe",
]


class StubRewriter:
    def __init__(self, rewrites):
        self.rewrites = rewrites
        self.calls = []

    def __call__(self, query):
        self.calls.append(query)
        return list(self.rewrites)


class Boom:
    def __call__(self, query):
        raise AssertionError("rewriter must not be called")


@pytest.fixture(scope="module")
def gs():
    return GitaSearch(rewrite=False)


@pytest.fixture(scope="module")
def model_ok(gs):
    try:
        from gita_search import embeddings

        embeddings.embed_query("test")
    except Exception as e:  # pragma: no cover - environment dependent
        pytest.skip(f"embedding model unavailable: {e}")
    return True


def ids(results):
    return [r["verse"]["id"] for r in results]


# --------------------------------------------------------------------------- reference routing
# Routing needs no embedding model: no search runs.

@pytest.mark.parametrize("query, expected", [
    ("2.47", ["2.47"]),
    ("2:47", ["2.47"]),
    ("What does 2.47 say?", ["2.47"]),
    ("BG 2.22", ["2.22"]),
    ("Gita 6:5", ["6.5"]),
    ("What is Gita 6:5?", ["6.5"]),
    ("Give me Bhagavad Gita 18.66.", ["18.66"]),
    ("chapter 4 verse 7", ["4.7"]),
    ("Chapter 4 verse 7 — what is it?", ["4.7"]),
    ("verses 62 and 63 of chapter 2", ["2.62", "2.63"]),
    ("Read me chapter 2, verses 62 and 63.", ["2.62", "2.63"]),
    ("2.62-64", ["2.62", "2.63", "2.64"]),
    ("What does Krishna say in 11.32?", ["11.32"]),
    ("2.47 and 3.19", ["2.47", "3.19"]),
])
def test_reference_routes_to_lookup(gs, query, expected):
    res = gs.hybrid_search(query, rewriter=Boom(), rewrite=True)
    assert ids(res) == expected
    assert all(r["route"] == "reference" for r in res)
    assert [r["rank"] for r in res] == list(range(1, len(res) + 1))


def test_reference_records_match_get_verse_and_get_range(gs):
    assert gs.hybrid_search("BG 2.47")[0]["verse"] == gs.get_verse("2.47")
    assert [r["verse"] for r in gs.hybrid_search("verses 62 and 63 of chapter 2")] == \
        gs.get_range(2, 62, 63)


def test_reference_to_missing_verse_is_an_error(gs):
    with pytest.raises(VerseNotFoundError, match="chapter 2 has verses 1-72"):
        gs.hybrid_search("What does 2.73 say?")
    with pytest.raises(VerseNotFoundError, match="out of bounds"):
        gs.hybrid_search("chapter 2 verses 70 to 75")


def test_reference_plan(gs):
    p = gs.plan("chapter 4 verse 7", rewrite=True, rewriter=Boom())
    assert p["route"] == "reference" and p["refs"] == ["4.7"] and p["queries"] == []


def test_route_off_searches_instead(gs, model_ok):
    res = gs.hybrid_search("What does 2.47 say?", route=False)
    assert all("route" not in r for r in res)


def test_routing_still_validates_arguments(gs):
    with pytest.raises(InvalidArgumentError, match="limit"):
        gs.hybrid_search("2.47", limit=0)
    with pytest.raises(InvalidArgumentError, match="unknown speaker"):
        gs.hybrid_search("2.47", speaker="Bhishma")


# --------------------------------------------------------------------------- speaker / chapter

def test_detected_filters_in_plan(gs):
    p = gs.plan("What does Arjuna ask in chapter 3?")
    assert p["route"] == "search"
    assert (p["speaker"], p["chapter"]) == ("Arjuna", 3)
    assert p["detected"] == {"speaker": "Arjuna", "chapter": 3}


def test_explicit_filters_win(gs):
    p = gs.plan("What does Arjuna ask in chapter 3?", speaker="Krishna", chapter=2)
    assert (p["speaker"], p["chapter"]) == ("Krishna", 2) and p["detected"] == {}


def test_detect_filters_off(gs):
    p = gs.plan("What does Arjuna ask in chapter 3?", detect_filters=False)
    assert (p["speaker"], p["chapter"]) == (None, None)


def test_speaker_and_chapter_applied(gs, model_ok):
    res = gs.hybrid_search("What does Arjuna ask in chapter 3?")
    assert res and all(r["verse"]["speaker"] == "Arjuna" and r["verse"]["chapter"] == 3
                       for r in res)
    assert {"3.1", "3.2", "3.36"} <= set(ids(res))


def test_speaker_only_applied(gs, model_ok):
    res = gs.hybrid_search("What question does Dhritarashtra ask Sanjaya?")
    assert ids(res) == ["1.1"]  # Dhritarashtra speaks one verse


def test_chapter_only_applied(gs, model_ok):
    res = gs.hybrid_search("In chapter 1, what does Duryodhana say to his teacher?")
    assert res and all(r["verse"]["chapter"] == 1 for r in res)


def test_detected_filters_dropped_when_they_match_nothing(gs, model_ok):
    # Krishna speaks no verse in chapter 1; the detected filters are dropped, not an empty result.
    assert gs.hybrid_search("Krishna", speaker="Krishna", chapter=1) == []  # explicit: kept
    res = gs.hybrid_search("What does Krishna say in chapter 1?")
    assert res


# --------------------------------------------------------------------------- rewriting

def test_rewrite_off_when_disabled(gs):
    assert gs.plan("I'm angry at my mom", rewriter=Boom())["queries"] == ["I'm angry at my mom"]


def test_rewrite_on_by_default(monkeypatch):
    monkeypatch.delenv("GITA_REWRITE", raising=False)
    stub = StubRewriter(ANGER_REWRITES)
    gs_default = GitaSearch(rewriter=stub)
    assert gs_default.rewrite_default is True
    assert gs_default.plan("I'm angry at my mom")["queries"] == ["I'm angry at my mom"] + ANGER_REWRITES


def test_rewrite_env_flag(monkeypatch):
    monkeypatch.setenv("GITA_REWRITE", "1")
    assert GitaSearch().rewrite_default is True
    monkeypatch.setenv("GITA_REWRITE", "0")
    assert GitaSearch().rewrite_default is False


class Failing:
    def __call__(self, query):
        raise RewriteError("no credentials")


def test_default_rewrite_failure_falls_back_to_original_query(monkeypatch):
    monkeypatch.delenv("GITA_REWRITE", raising=False)
    g = GitaSearch(rewriter=Failing())
    p = g.plan("I'm angry at my mom")
    assert p["queries"] == ["I'm angry at my mom"] and "rewrite_error" in p
    with pytest.raises(RewriteError):  # an explicit rewrite=True still raises
        g.plan("I'm angry at my mom", rewrite=True)


def test_rewrite_plan_keeps_original_first(gs):
    stub = StubRewriter(ANGER_REWRITES + ["I'm angry at my mom", "  ", "anger and wrath, the gate of hell"])
    p = gs.plan("I'm angry at my mom", rewrite=True, rewriter=stub)
    assert p["queries"] == ["I'm angry at my mom"] + ANGER_REWRITES
    assert stub.calls == ["I'm angry at my mom"]


def test_rewrite_off_equals_plain_hybrid(gs, model_ok):
    q = "I'm angry at my mom"
    off = gs.hybrid_search(q, rewrite=False, rewriter=Boom())
    plain = gs.hybrid_search(q, route=False, detect_filters=False)
    assert off == plain and len(off) == 10


def test_rewrite_finds_verses_the_plain_query_misses(gs, model_ok):
    q = "I'm angry at my mom"
    off = gs.hybrid_search(q, rewrite=False)
    on = gs.hybrid_search(q, rewrite=True, rewriter=StubRewriter(ANGER_REWRITES))
    assert len(on) == 10
    # wrath as the gate of hell; speech causing no annoyance; one's own duty; equal-minded
    target = {"16.21", "17.15", "3.35", "12.18"}
    assert target <= set(ids(on))
    assert not target & set(ids(off))
    scores = [r["score"] for r in on]
    assert scores == sorted(scores, reverse=True)
    for r in on:
        assert r["query_ranks"] and set(r["query_ranks"]) <= {q, *ANGER_REWRITES}
    assert on[ids(on).index("17.15")]["query_ranks"][ANGER_REWRITES[1]] == 1


def test_rewrite_applies_detected_filters_to_every_query(gs, model_ok):
    res = gs.hybrid_search("What does Arjuna ask in chapter 3?", rewrite=True,
                           rewriter=StubRewriter(["confusing words about action and knowledge",
                                                  "by what is a man impelled to sin"]))
    assert res and all(r["verse"]["speaker"] == "Arjuna" and r["verse"]["chapter"] == 3
                       for r in res)


def test_clean_rewrites_caps_at_five():
    assert len(clean_rewrites("q", [f"query {i}" for i in range(8)])) == 5
    assert clean_rewrites("Q", ["q", "- a", "a", 3, ""]) == ["a"]


# --------------------------------------------------------------------------- ClaudeRewriter

class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


def fake_client(text, stop_reason="end_turn"):
    msgs = FakeMessages(SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)]))
    return SimpleNamespace(beta=SimpleNamespace(messages=msgs)), msgs


def test_claude_rewriter_parses_and_caches():
    client, msgs = fake_client(json.dumps({"queries": ANGER_REWRITES}))
    rw = ClaudeRewriter(client=client)
    assert rw("I'm angry at my mom") == ANGER_REWRITES
    assert msgs.kwargs["model"] == "claude-opus-5-5"
    assert msgs.kwargs["output_config"]["format"]["type"] == "json_schema"
    assert "Besant" in msgs.kwargs["system"]
    assert msgs.kwargs["messages"][0]["content"].endswith("I'm angry at my mom")
    msgs.response = None  # a second call must come from the cache
    assert rw("I'm angry at my mom") == ANGER_REWRITES


@pytest.mark.parametrize("text, stop", [
    ("not json", "end_turn"),
    (json.dumps({"queries": []}), "end_turn"),
    (json.dumps({"queries": ANGER_REWRITES}), "refusal"),
])
def test_claude_rewriter_errors(text, stop):
    client, _ = fake_client(text, stop)
    with pytest.raises(RewriteError):
        ClaudeRewriter(client=client)("I'm angry at my mom")


def test_rewrite_error_propagates_from_search(gs):
    client, _ = fake_client("not json")
    with pytest.raises(RewriteError):
        gs.hybrid_search("I'm angry at my mom", rewrite=True, rewriter=ClaudeRewriter(client=client))
