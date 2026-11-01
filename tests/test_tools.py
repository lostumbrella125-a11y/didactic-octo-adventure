"""Unit tests for every search tool. Run: python3 -m pytest

Semantic and hybrid tests need the local embedding model (downloaded once, ~130 MB); they are
skipped with a reason if it cannot be loaded.
"""

import json
import os
import shutil
import sqlite3

import pytest

from gita_search import (
    GitaSearch,
    IndexMissingError,
    InvalidArgumentError,
    VerseNotFoundError,
)
from gita_search.core import DEFAULT_DB_PATH, ROOT

GITA_JSON = os.path.join(ROOT, "data", "gita.json")
SPEAKERS = {"Krishna", "Arjuna", "Sanjaya", "Dhritarashtra"}


@pytest.fixture(scope="module")
def gs():
    return GitaSearch()


@pytest.fixture(scope="module")
def stored():
    with open(GITA_JSON, encoding="utf-8") as f:
        return {r["id"]: r for r in json.load(f)}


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


def assert_records_unmodified(results, stored):
    for r in results:
        assert r["verse"] == stored[r["verse"]["id"]]


# --------------------------------------------------------------------------- get_verse

def test_get_verse_2_47(gs, stored):
    v = gs.get_verse("2.47")
    assert v["id"] == "2.47" and v["chapter"] == 2 and v["verse"] == 47
    assert v["translation"] == (
        "Thy business is with the action only, never with its fruits; so let not the fruit of "
        "action be thy motive, nor be thou to inaction attached."
    )
    assert v["speaker"] == "Krishna" and v["addressee"] == "Arjuna"
    assert v == stored["2.47"]


def test_get_verse_returns_every_record_exactly_as_stored(gs, stored):
    for vid, rec in stored.items():
        assert gs.get_verse(vid) == rec


@pytest.mark.parametrize("bad", ["2.73", "19.1", "0.1", "18.79", "2.0"])
def test_get_verse_nonexistent_id(gs, bad):
    with pytest.raises(VerseNotFoundError, match="does not exist"):
        gs.get_verse(bad)


@pytest.mark.parametrize("bad", ["2.47a", "abc", "", "2", "2:47", "BG 2.47", "2.47.1", "-2.47"])
def test_get_verse_malformed_id(gs, bad):
    with pytest.raises(InvalidArgumentError, match="invalid verse id"):
        gs.get_verse(bad)


def test_get_verse_non_string(gs):
    with pytest.raises(InvalidArgumentError):
        gs.get_verse(2.47)


def test_invalid_id_error_names_valid_range(gs):
    with pytest.raises(VerseNotFoundError, match="chapter 2 has verses 1-72"):
        gs.get_verse("2.73")


# --------------------------------------------------------------------------- get_range

def test_get_range(gs, stored):
    vs = gs.get_range(2, 45, 50)
    assert [v["id"] for v in vs] == ["2.45", "2.46", "2.47", "2.48", "2.49", "2.50"]
    assert all(v == stored[v["id"]] for v in vs)


def test_get_range_single_and_whole_chapter(gs):
    assert [v["id"] for v in gs.get_range(18, 66, 66)] == ["18.66"]
    assert len(gs.get_range(18, 1, 78)) == 78


@pytest.mark.parametrize("args", [(2, 70, 73), (2, 0, 3), (19, 1, 2)])
def test_get_range_out_of_bounds(gs, args):
    with pytest.raises((VerseNotFoundError, InvalidArgumentError)):
        gs.get_range(*args)


def test_get_range_reversed(gs):
    with pytest.raises(InvalidArgumentError, match="greater than"):
        gs.get_range(2, 50, 45)


# --------------------------------------------------------------------------- keyword_search

def test_keyword_search_finds_2_47(gs, stored):
    res = gs.keyword_search("fruits of action")
    assert ids(res)[0] == "2.47"
    assert [r["rank"] for r in res] == list(range(1, len(res) + 1))
    scores = [r["score"] for r in res]
    assert scores == sorted(scores, reverse=True)
    assert_records_unmodified(res, stored)


def test_keyword_search_speaker_filter(gs, stored):
    res = gs.keyword_search("kinsmen slay", speaker="Arjuna", limit=20)
    assert res and all(r["verse"]["speaker"] == "Arjuna" for r in res)
    unfiltered = gs.keyword_search("kinsmen slay", limit=50)
    assert {r["verse"]["speaker"] for r in unfiltered} != {"Arjuna"}


def test_keyword_search_speaker_case_insensitive(gs):
    res = gs.keyword_search("action", speaker="krishna", limit=5)
    assert all(r["verse"]["speaker"] == "Krishna" for r in res)


def test_keyword_search_chapter_filter(gs):
    res = gs.keyword_search("yoga", chapter=6, limit=50)
    assert res and all(r["verse"]["chapter"] == 6 for r in res)


def test_keyword_search_diacritic_insensitive_transliteration(gs):
    # "karmani" should match IAST "karmaṇi"
    import unicodedata

    def fold(t):
        return "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))

    res = gs.keyword_search("karmani", limit=50)
    assert res and all("karmani" in fold(r["verse"]["transliteration"]) for r in res)
    assert any("karmaṇi" in r["verse"]["transliteration"] for r in res)


def test_keyword_search_limit(gs):
    assert len(gs.keyword_search("thou", limit=3)) == 3


def test_keyword_search_fts_syntax_is_literal(gs):
    # FTS5 operators/quotes in user input must not raise syntax errors
    gs.keyword_search('action AND "fruit" NOT ( NEAR *', limit=5)


def test_keyword_search_no_match_returns_empty(gs):
    assert gs.keyword_search("xylophone") == []


@pytest.mark.parametrize("kwargs, msg", [
    ({"query": ""}, "non-empty"),
    ({"query": "!!!"}, "no searchable words"),
    ({"query": "action", "speaker": "Duryodhana"}, "unknown speaker"),
    ({"query": "action", "chapter": 19}, "chapter"),
    ({"query": "action", "limit": 0}, "limit"),
    ({"query": "action", "limit": 51}, "limit"),
])
def test_keyword_search_invalid_args(gs, kwargs, msg):
    with pytest.raises(InvalidArgumentError, match=msg):
        gs.keyword_search(**kwargs)


# --------------------------------------------------------------------------- semantic_search

def test_semantic_search_relevance(gs, model_ok, stored):
    res = gs.semantic_search("you have a right to act but not to the results", limit=5)
    assert "2.47" in ids(res)
    assert_records_unmodified(res, stored)
    scores = [r["score"] for r in res]
    assert scores == sorted(scores, reverse=True) and all(-1 <= s <= 1 for s in scores)


def test_semantic_search_paraphrase_without_shared_words(gs, model_ok):
    # Besant writes "slain"/"slayeth"; the query shares no content words with 2.19-2.20.
    res = gs.semantic_search("the soul cannot be killed", limit=5)
    assert {"2.19", "2.20"} & set(ids(res))


def test_semantic_search_speaker_filter(gs, model_ok):
    res = gs.semantic_search("I do not want to fight my relatives", speaker="Arjuna", limit=10)
    assert len(res) == 10 and all(r["verse"]["speaker"] == "Arjuna" for r in res)


def test_semantic_search_chapter_filter(gs, model_ok):
    res = gs.semantic_search("meditation posture", chapter=6, limit=5)
    assert all(r["verse"]["chapter"] == 6 for r in res)


def test_semantic_search_invalid_speaker(gs):
    with pytest.raises(InvalidArgumentError, match="unknown speaker"):
        gs.semantic_search("anything", speaker="Bhishma")


# --------------------------------------------------------------------------- hybrid_search

def test_hybrid_search_fuses_both(gs, model_ok, stored):
    res = gs.hybrid_search("fruits of action", limit=10)
    assert ids(res)[0] == "2.47"
    top = res[0]
    assert top["keyword_rank"] == 1 and top["semantic_rank"] == 1
    assert top["score"] == pytest.approx(2 / 61, abs=1e-6)  # RRF, k=60
    assert_records_unmodified(res, stored)
    scores = [r["score"] for r in res]
    assert scores == sorted(scores, reverse=True)


def test_hybrid_search_speaker_filter(gs, model_ok):
    res = gs.hybrid_search("what should I do", speaker="Arjuna", limit=10)
    assert res and all(r["verse"]["speaker"] == "Arjuna" for r in res)


def test_hybrid_search_chapter_filter(gs, model_ok):
    res = gs.hybrid_search("death", chapter=8, limit=5)
    assert res and all(r["verse"]["chapter"] == 8 for r in res)


def test_hybrid_search_invalid_chapter(gs):
    with pytest.raises(InvalidArgumentError, match="chapter"):
        gs.hybrid_search("death", chapter=0)


# --------------------------------------------------------------------------- index integrity

def test_missing_index_is_a_clear_error(tmp_path):
    db = tmp_path / "plain.sqlite"
    shutil.copy(DEFAULT_DB_PATH, db)
    con = sqlite3.connect(db)
    con.execute("DROP TABLE IF EXISTS verses_fts")
    con.execute("DROP TABLE IF EXISTS verse_embeddings")
    con.execute("DROP TABLE IF EXISTS index_meta")
    con.commit()
    con.close()
    g = GitaSearch(str(db))
    assert g.get_verse("2.47")["id"] == "2.47"  # lookups work without an index
    with pytest.raises(IndexMissingError, match="gita_search.index"):
        g.keyword_search("action")
    with pytest.raises(IndexMissingError, match="gita_search.index"):
        g.semantic_search("action")


def test_stale_index_is_detected(tmp_path):
    db = tmp_path / "stale.sqlite"
    shutil.copy(DEFAULT_DB_PATH, db)
    con = sqlite3.connect(db)
    con.execute("UPDATE verses SET translation = translation || ' x' WHERE id = '2.47'")
    con.commit()
    con.close()
    g = GitaSearch(str(db))
    with pytest.raises(IndexMissingError, match="out of date"):
        g.keyword_search("action")
    with pytest.raises(IndexMissingError, match="out of date"):
        g.semantic_search("action")


def test_keyword_index_rebuild(tmp_path):
    from gita_search.index import build

    db = tmp_path / "rebuild.sqlite"
    shutil.copy(DEFAULT_DB_PATH, db)
    build(str(db), embeddings=False)
    assert ids(GitaSearch(str(db)).keyword_search("fruits of action"))[0] == "2.47"


def test_index_does_not_touch_verses_table(stored):
    con = sqlite3.connect(f"file:{DEFAULT_DB_PATH}?mode=ro", uri=True)
    assert con.execute("SELECT COUNT(*) FROM verses").fetchone()[0] == len(stored) == 700
    n_vec = con.execute("SELECT COUNT(*) FROM verse_embeddings").fetchone()[0]
    assert n_vec == 700
    assert {r[0] for r in con.execute("SELECT DISTINCT speaker FROM verses")} == SPEAKERS
