"""eval/api_run.py against a tiny local fake SSE server that follows the contract."""
import json
import re

import ml_helpers as H
import pytest

api_run = H.load_module("api_run", H.EVAL / "api_run.py")
scorer = H.load_module("gita_eval_score_t", H.EVAL / "score.py")


def write_questions(tmp_path, rows, name="q.json"):
    p = tmp_path / name
    p.write_text(json.dumps(rows, ensure_ascii=False))
    return str(p)


QUESTIONS = [{"id": "syn-topic", "question": "What does Krishna say about anger?", "type": "topic"},
             {"id": "syn-life", "question": "A coworker insults me and I want revenge.", "type": "life_situation"},
             {"id": "syn-na", "question": "This one will fail in the pipeline.", "type": "not_addressed"}]


@pytest.fixture(scope="module")
def vs():
    return H.verses()


def test_english_run_parses_reconstructs_and_scores(tmp_path, vs):
    users_db = tmp_path / "users.sqlite"
    with H.FakeApi(daily_limit=2, users_db=users_db) as fake:
        qfile = write_questions(tmp_path, QUESTIONS)
        out = tmp_path / "run.json"
        api_run.main(["--base-url", fake.base_url, "--questions", qfile, "--out", str(out), "--workers", "2",
                      "--users-db", str(users_db)])
        assert fake.asks == 3
    res = json.loads(out.read_text())
    assert res["source"] == "api" and res["settings"]["language"] == "en"
    assert res["settings"]["run_a"]["computed"] is False
    # daily limit 2 per user -> a second fresh eval user was signed up
    assert len(res["users"]) == 2 and all("token" not in u and "password" not in u for u in res["users"])
    qs = {q["id"]: q for q in res["questions"]}
    assert [q["id"] for q in res["questions"]] == ["syn-topic", "syn-life", "syn-na"]

    ok = qs["syn-topic"]["run_b"]
    assert ok["http_status"] == 200 and ok["error"] is None
    assert ok["stream_valid"] is True and ok["deltas_match_done"] is True
    names = [e[0] for e in ok["events"]]
    assert names[0] == "meta" and names[-1] == "done" and "verse" in names
    t = ok["timing"]
    assert 0 <= t["first_status_s"] <= t["first_text_s"] <= t["done_s"]
    assert [b["type"] for b in ok["blocks"]] == ["text", "text", "verse", "verse", "text"]
    ans = ok["answer"]
    assert "{{verse:2.62}}" in ans and "{{verse:2.63}}" in ans
    assert re.search(r"\{\{quote:2\.63\|From anger proceedeth delusion\}\}", ans)
    assert "“" not in ans  # the exact inline quote was turned back into a placeholder
    assert H.PROSE["en"]["meaning"] in ans
    assert ok["cited_ids"] == ["2.62", "2.63"]
    m = ok["metrics"]
    assert m["source"] == "api+answer_logs" and m["cost_usd"] == 0.0425 and m["tool_calls"] == 2
    assert m["tokens"] == {"input": 100, "output": 50, "cache_read": 1000, "cache_creation": 10}
    assert m["total_tokens"] == 1160 and m["seconds"] == t["done_s"] and m["server_seconds"] == 3.5

    bad = qs["syn-na"]["run_b"]
    assert bad["error"]["code"] == "pipeline_failed" and bad["answer"] == "" and bad["stream_valid"] is True
    assert res["summary"]["errors"] == 1 and res["summary"]["error_codes"] == ["pipeline_failed"]

    # eval/score.py accepts the output as Run B input
    key = [{"id": "syn-topic", "must_have": ["2.62", "2.63"], "acceptable": []},
           {"id": "syn-life", "must_have": ["2.63"], "acceptable": ["2.62"]},
           {"id": "syn-na", "must_have": [], "acceptable": []}]
    gita = [{"id": v["id"], "sanskrit": v["sanskrit"], "transliteration": v["transliteration"],
             "translation": v["translation"]} for v in vs.values()]
    sc = scorer.score(res, key, gita)
    assert sc["answer_format"] == "placeholders"
    assert sc["grounding"]["critical_failures"] == 0, sc["grounding"]["failures"]
    per = {q["id"]: q for q in sc["questions"]}
    assert per["syn-topic"]["run_b"]["must_have_recall"] == 1.0
    assert per["syn-topic"]["run_b"]["citation_precision"] == 1.0
    assert per["syn-topic"]["run_b"]["cost"]["cost_usd"] == 0.0425
    assert sc["cost_per_answer"]["cost_usd"]["n"] == 2


def test_multilingual_run_sets_profile_language_and_keeps_base_ids(tmp_path, vs):
    rows = json.loads((H.ML / "questions.ta.json").read_text())[:2]
    with H.FakeApi() as fake:
        res = api_run.run(fake.base_url, write_questions(tmp_path, rows), workers=1, log=lambda *_: None)
        assert all(u["language"] == "ta" for u in fake.users.values())
    assert res["settings"]["language"] == "ta" and res["settings"]["eval_language"] == "ta"
    for q, r in zip(res["questions"], rows, strict=False):
        assert q["id"] == r["base_id"] and q["eval_language"] == "ta" and q["language"] == "ta"
        rb = q["run_b"]
        assert rb["meta_language"] == "ta" and rb["answer_language"] == "ta"
        card = next(b["card"] for b in rb["blocks"] if b["type"] == "verse")
        assert card["user_script"]["script"] == "tamil"
        assert H.PROSE["ta"]["summary"] in rb["answer"]


def test_hinglish_file_uses_hi_profile(tmp_path):
    rows = json.loads((H.ML / "questions.hi-Latn.json").read_text())[:1]
    with H.FakeApi() as fake:
        res = api_run.run(fake.base_url, write_questions(tmp_path, rows), workers=1, log=lambda *_: None)
        assert [u["language"] for u in fake.users.values()] == ["hi"]
    assert res["settings"]["language"] == "hi" and res["questions"][0]["eval_language"] == "hi-Latn"


def test_login_mode_and_rate_limit_error(tmp_path):
    with H.FakeApi(daily_limit=1) as fake:
        qfile = write_questions(tmp_path, QUESTIONS[:2])
        res = api_run.run(fake.base_url, qfile, workers=1, email="me@example.com", password="secret-pass-1",
                          signup_if_missing=True, log=lambda *_: None)
    assert len(res["users"]) == 1 and res["users"][0]["email"] == "me@example.com"
    errs = [q["run_b"]["error"] for q in res["questions"]]
    assert errs[0] is None
    assert errs[1]["code"] == "rate_limited" and errs[1]["http_status"] == 429


def test_run_a_from_file(tmp_path):
    prev = {"questions": [{"id": "syn-topic", "run_a": {"top10": ["2.62", "2.63"]}}]}
    pf = tmp_path / "prev.json"
    pf.write_text(json.dumps(prev))
    with H.FakeApi() as fake:
        res = api_run.run(fake.base_url, write_questions(tmp_path, QUESTIONS[:1]), run_a_from=str(pf),
                          log=lambda *_: None)
    assert res["questions"][0]["run_a"]["top10"] == ["2.62", "2.63"]
    assert res["settings"]["run_a"]["computed"] is True


def test_placeholder_reconstruction_rules(vs):
    tr = vs["2.47"]["translation"]
    part = tr.split(";")[0]
    md = f"Krishna says “{part}” (2.47), and “not the stored words” (2.47), and “{part}” (2.48)."
    out = api_run.unrender_quotes(md, vs)
    assert f"{{{{quote:2.47|{part}}}}}" in out
    assert "“not the stored words” (2.47)" in out      # not verse text: left for score.py to judge
    assert f"“{part}” (2.48)" in out                     # attributed to the wrong verse: left as is
    blocks = [{"type": "text", "section": "summary", "markdown": "Yes.\n\n"},
              {"type": "verse", "card": H.card("2.47", "en", None, vs)},
              {"type": "text", "section": "interpretation", "markdown": "Act.\n"}]
    assert api_run.placeholder_answer(blocks, vs) == "Yes.\n\n{{verse:2.47}}\n\nAct.\n"


def test_answer_logs_tolerates_missing_table(tmp_path):
    import sqlite3
    db = tmp_path / "u.sqlite"
    sqlite3.connect(db).execute("CREATE TABLE users (id TEXT)").connection.commit()
    logs, warn = api_run.read_answer_logs(str(db), ["m_1"])
    assert logs == {} and "no answer_logs" in warn
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE answer_logs (message_id TEXT, tokens_input INTEGER, tokens_output INTEGER, "
                "cost_usd REAL, tool_calls TEXT)")
    con.execute("INSERT INTO answer_logs VALUES ('m_1', 10, 5, 0.01, 'hybrid_search,get_verse')")
    con.commit()
    logs, warn = api_run.read_answer_logs(str(db), ["m_1"])
    assert warn is None
    assert logs["m_1"]["tokens"]["input"] == 10 and logs["m_1"]["tool_calls"] == ["hybrid_search", "get_verse"]
    assert logs["m_1"]["total_tokens"] == 15


def test_stream_violation_is_recorded(tmp_path, monkeypatch):
    with H.FakeApi() as fake:
        orig = fake.stream

        def broken(u, q):
            # status after the answer started: a contract violation
            return orig(u, q).replace(b"event: done", b"event: status\ndata: {\"stage\": \"checking\", "
                                      b"\"detail\": null}\n\nid: 99\nevent: done", 1)
        fake.stream = broken
        res = api_run.run(fake.base_url, write_questions(tmp_path, QUESTIONS[:1]), log=lambda *_: None)
    rb = res["questions"][0]["run_b"]
    assert rb["stream_valid"] is False and "status after answer" in rb["stream_error"]
    assert res["summary"]["stream_invalid"] == ["syn-topic"]
