from __future__ import annotations

import json
import logging
import re
import sqlite3
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from conftest import Api, FakePipeline, check_error, check_json, contract, stream_events
from fake_pipeline import SECRET as PIPE_SECRET
from fake_pipeline import verse_card
from fastapi.testclient import TestClient
from gita_server.app import create_app

from pipeline.interface import AnswerRequest, PipelineEvent, Status, TextDelta

LOG_FIELDS = {"request_id", "user_id", "conversation_id", "message_id", "language", "started_at", "seconds",
              "model", "tokens", "cost_usd", "tool_calls", "tool_rounds", "direct_lookup", "attempts", "redacted",
              "cited", "outcome"}


def raw_ids(text: str) -> list[int]:
    return [int(m) for m in re.findall(r"^id: (\d+)$", text, flags=re.MULTILINE)]


def test_event_order_and_payloads(api: Api) -> None:
    token = api.signup(language="ta")
    r = api.ask(token)
    events = stream_events(r)
    names = [e for e, _ in events]
    assert names[:2] == ["meta", "status"]
    assert events[1][1] == {"stage": "understanding", "detail": None}
    assert names[-1] == "done"
    assert names == ["meta", "status", "status", "status", "status", "status", "text", "text", "text",
                     "verse", "text", "text", "text", "done"]
    assert [d["detail"] for e, d in events if e == "status"][2] == "2.47"
    ids = raw_ids(r.text)
    assert ids == list(range(1, len(events) + 1))
    # every frame is `id`, `event`, one-line `data`
    for frame in r.text.strip().split("\n\n"):
        lines = frame.split("\n")
        assert len(lines) == 3 and lines[0].startswith("id: ") and lines[1].startswith("event: ")
        assert lines[2].startswith("data: ")
    meta = events[0][1]
    assert meta["language"] == "ta"
    done = events[-1][1]
    assert done["message_id"] == meta["message_id"]
    pipe_req = api.pipeline.requests[-1]
    _, expected_done = api.pipeline.answer_parts(pipe_req, 1)
    assert done["answer"]["blocks"] == expected_done.blocks
    assert done["answer"]["cited"] == ["2.47"] and done["answer"]["language"] == "ta"
    assert done["text"] == expected_done.text
    assert done["usage"]["questions_today"] == 1
    contract.validate("Answer", done["answer"])


def test_deltas_concatenate_to_blocks(api: Api) -> None:
    token = api.signup()
    events = api.ask_ok(token)
    rebuilt: list[dict[str, Any]] = []
    for e, d in events:
        if e == "text":
            if rebuilt and rebuilt[-1]["type"] == "text" and rebuilt[-1]["section"] == d["section"]:
                rebuilt[-1]["markdown"] += d["delta"]
            else:
                rebuilt.append({"type": "text", "section": d["section"], "markdown": d["delta"]})
        elif e == "verse":
            rebuilt.append({"type": "verse", "card": d["card"]})
    assert rebuilt == events[-1][1]["answer"]["blocks"]


def test_verse_card_is_verbatim_and_user_script(api: Api) -> None:
    conn = sqlite3.connect("file:" + api.settings.gita_db_path + "?mode=ro", uri=True)
    row = conn.execute("SELECT sanskrit, transliteration, translation FROM verses WHERE id='2.47'").fetchone()
    conn.close()
    for lang, script in (("ta", "tamil"), ("en", None), ("hi", None), ("gu", "gujarati")):
        token = api.signup(language=lang)
        card = next(d["card"] for e, d in api.ask_ok(token) if e == "verse")
        assert (card["sanskrit"], card["iast"], card["translation"]) == row
        assert (card["user_script"] or {}).get("script") == script
        contract.validate("VerseCard", card)


def test_pipeline_error_becomes_sse_error(api: Api) -> None:
    token = api.signup()
    for code in ("pipeline_failed", "service_unavailable", "timeout"):
        api.pipeline.mode, api.pipeline.error_code = "error", code
        r = api.ask(token)
        events = stream_events(r)
        assert [e for e, _ in events] == ["meta", "status", "status", "error"]
        assert events[-1][1]["code"] == code
        assert PIPE_SECRET not in r.text and "Pipeline says" not in r.text


@pytest.mark.parametrize("mode", ["raise", "raise_now", "no_done"])
def test_pipeline_raising_is_pipeline_failed(api: Api, mode: str) -> None:
    token = api.signup()
    api.pipeline.mode = mode
    r = api.ask(token)
    events = stream_events(r)
    assert events[-1] == ("error", {"code": "pipeline_failed",
                                    "message": "Sorry, something went wrong while answering. Please try again."})
    assert "Traceback" not in r.text and "RuntimeError" not in r.text and PIPE_SECRET not in r.text
    conv = check_json(api.client.get(f"/v1/conversations/{events[0][1]['conversation_id']}", headers=api.h(token)),
                      200, "Conversation")
    assert conv["messages"][-1]["error"] == "pipeline_failed"
    assert PIPE_SECRET not in json.dumps(conv)


def test_timeout(make_api: Callable[..., Api]) -> None:
    api = make_api(pipeline_timeout_s=0.3)
    token = api.signup()
    api.pipeline.mode, api.pipeline.delay = "slow", 1.0
    events = api.ask_ok(token)
    assert events[-1] == ("error", {"code": "timeout", "message": "Sorry, the answer took too long. Please try again."})
    assert not any(e in ("text", "verse") for e, _ in events)
    conv = check_json(api.client.get(f"/v1/conversations/{events[0][1]['conversation_id']}", headers=api.h(token)),
                      200, "Conversation")
    assert conv["messages"][-1]["error"] == "timeout"
    conn = sqlite3.connect(api.settings.users_db_path)
    assert conn.execute("SELECT outcome FROM answer_logs").fetchall() == [("timeout",)]
    conn.close()


def test_ping_while_idle(make_api: Callable[..., Api]) -> None:
    api = make_api(sse_ping_s=0.1)
    token = api.signup()
    api.pipeline.mode, api.pipeline.delay = "slow", 0.45
    r = api.ask(token)
    events = stream_events(r)
    assert events[-1][0] == "done"
    assert r.text.count(": ping\n\n") >= 2
    assert raw_ids(r.text) == list(range(1, len(events) + 1))


class _LateStatusPipeline:
    def stream(self, request: AnswerRequest) -> Iterator[PipelineEvent]:
        fake = FakePipeline()
        events, done = fake.answer_parts(request, 1)
        yield Status("searching")
        yield events[0]
        yield Status("checking")  # not allowed after the answer started: dropped by the server
        yield TextDelta("summary", "")  # empty delta: dropped
        yield from events[1:]
        yield done
        yield Status("writing")  # after Done: ignored


def test_status_after_answer_is_dropped(make_settings: Callable[..., Any]) -> None:
    with TestClient(create_app(make_settings(), _LateStatusPipeline())) as client:  # type: ignore[arg-type]
        r = client.post("/v1/auth/signup", json={"email": "s@example.com", "password": "12345678"})
        token = r.json()["token"]
        r = client.post("/v1/ask", json={"question": "q"}, headers={"Authorization": f"Bearer {token}"})
        events = stream_events(r)
        assert [e for e, _ in events].count("status") == 2
        assert events[-1][0] == "done"


def test_pipeline_unavailable_is_503_and_not_counted(make_settings: Callable[..., Any],
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    # No pipeline injected and creating the real one fails (e.g. no API key): 503 before the stream, not counted.
    import gita_server.app as app_mod

    def broken() -> Any:
        raise RuntimeError(PIPE_SECRET)

    monkeypatch.setattr(app_mod, "default_pipeline_factory", broken)
    with TestClient(create_app(make_settings())) as client:
        token = client.post("/v1/auth/signup", json={"email": "n@example.com", "password": "12345678"}).json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        check_error(client.post("/v1/ask", json={"question": "q"}, headers=h), 503, "service_unavailable")
        assert check_json(client.get("/v1/me", headers=h), 200, "User")["usage"]["questions_today"] == 0
        # once the factory works, the pipeline is created lazily
        monkeypatch.setattr(app_mod, "default_pipeline_factory", FakePipeline)
        assert stream_events(client.post("/v1/ask", json={"question": "q"}, headers=h))[-1][0] == "done"


def test_create_app_without_pipeline_module_starts(make_settings: Callable[..., Any]) -> None:
    # In this worktree `pipeline.create_pipeline` may not exist: the app must still start and serve /health.
    with TestClient(create_app(make_settings())) as client:
        check_json(client.get("/health"), 200, "Health")


def test_ask_validation(api: Api) -> None:
    token = api.signup()
    for body in ({}, {"question": ""}, {"question": "   "}, {"question": "x" * 1001}, {"question": 12},
                 {"question": "q", "conversation_id": 5}):
        err = check_error(api.client.post("/v1/ask", json=body, headers=api.h(token)), 400, "invalid_request")
        assert err["error"]["details"]["fields"]
    # 1000 chars after trimming is fine
    stream_events(api.client.post("/v1/ask", json={"question": "  " + "x" * 1000 + "  "}, headers=api.h(token)))
    assert api.pipeline.requests[-1].question == "x" * 1000


def test_answer_log_row_and_json_line(api: Api, caplog: pytest.LogCaptureFixture) -> None:
    token = api.signup(language="te")
    with caplog.at_level(logging.INFO, logger="gita.answers"):
        events = api.ask_ok(token)
    recs = [r for r in caplog.records if r.name == "gita.answers"]
    assert len(recs) == 1
    fields = recs[0].fields  # type: ignore[attr-defined]
    assert set(fields) == LOG_FIELDS
    meta = events[0][1]
    assert fields["message_id"] == meta["message_id"] and fields["conversation_id"] == meta["conversation_id"]
    assert fields["outcome"] == "ok" and fields["language"] == "te" and fields["cited"] == ["2.47"]
    assert fields["tokens"] == {"input": 100, "output": 50, "cache_read": 10, "cache_creation": 5}
    assert fields["tool_calls"] == ["keyword_search", "get_verse"] and fields["model"] == "fake-model"
    assert fields["request_id"] == api.pipeline.requests[-1].request_id and fields["request_id"]
    conn = sqlite3.connect(api.settings.users_db_path)
    conn.row_factory = sqlite3.Row
    row = dict(conn.execute("SELECT * FROM answer_logs").fetchone())
    conn.close()
    assert row["message_id"] == meta["message_id"] and row["outcome"] == "ok"
    assert row["tokens_input"] == 100 and row["tokens_cache_creation"] == 5 and row["cost_usd"] == 0.0012
    assert json.loads(row["tool_calls"]) == ["keyword_search", "get_verse"] and row["tool_rounds"] == 2
    assert row["direct_lookup"] == 0 and row["attempts"] == 1 and row["redacted"] == 0
    assert json.loads(row["cited"]) == ["2.47"] and row["request_id"] == fields["request_id"]


def test_request_id_header_matches_pipeline_request(api: Api) -> None:
    token = api.signup()
    r = api.ask(token)
    stream_events(r)
    assert r.headers["x-request-id"] == api.pipeline.requests[-1].request_id


def test_fake_verse_card_schema() -> None:
    for lang in ("en", "hi", "ta", "te", "kn", "ml", "mr", "bn", "gu"):
        contract.validate("VerseCard", verse_card("18.66", lang))
