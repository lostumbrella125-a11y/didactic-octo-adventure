from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

from conftest import Api, check_error, check_json


def test_limit_429_with_details_and_retry_after(make_api: Callable[..., Api]) -> None:
    api = make_api(rate_limit_per_day=3)
    api.clock.set(datetime(2026, 11, 1, 23, 0, tzinfo=timezone.utc))
    token = api.signup()
    for i in range(3):
        events = api.ask_ok(token, f"question {i}")
        assert events[-1][0] == "done"
        assert events[-1][1]["usage"]["questions_today"] == i + 1
        assert events[-1][1]["usage"]["daily_limit"] == 3
    r = api.ask(token, "question 4")
    err = check_error(r, 429, "rate_limited")
    assert err["error"]["details"] == {"limit": 3, "resets_at": "2026-11-02T00:00:00Z"}
    retry = int(r.headers["retry-after"])
    assert 3590 <= retry <= 3600
    me = check_json(api.client.get("/v1/me", headers=api.h(token)), 200, "User")
    assert me["usage"] == {"questions_today": 3, "daily_limit": 3, "resets_at": "2026-11-02T00:00:00Z"}
    # the rejected request created nothing
    convs = check_json(api.client.get("/v1/conversations", headers=api.h(token)), 200, "ConversationList")
    assert len(convs["conversations"]) == 3


def test_counted_even_when_pipeline_fails(make_api: Callable[..., Api]) -> None:
    api = make_api(rate_limit_per_day=3)
    token = api.signup()
    api.pipeline.mode = "error"
    for _ in range(2):
        events = api.ask_ok(token)
        assert events[-1][0] == "error"
    api.pipeline.mode = "raise"
    assert api.ask_ok(token)[-1][0] == "error"
    api.pipeline.mode = "ok"
    check_error(api.ask(token), 429, "rate_limited")


def test_not_counted_when_validation_or_404_fails(make_api: Callable[..., Api]) -> None:
    api = make_api(rate_limit_per_day=1)
    token = api.signup()
    check_error(api.client.post("/v1/ask", json={"question": "   "}, headers=api.h(token)), 400, "invalid_request")
    check_error(api.ask(token, "q", conversation_id="c_missing"), 404, "not_found")
    me = check_json(api.client.get("/v1/me", headers=api.h(token)), 200, "User")
    assert me["usage"]["questions_today"] == 0
    assert api.ask_ok(token)[-1][0] == "done"


def test_other_users_unaffected(make_api: Callable[..., Api]) -> None:
    api = make_api(rate_limit_per_day=2)
    a, b = api.signup(), api.signup()
    api.ask_ok(a)
    api.ask_ok(a)
    check_error(api.ask(a), 429, "rate_limited")
    assert api.ask_ok(b)[-1][0] == "done"
    assert api.ask_ok(b)[-1][0] == "done"
    check_error(api.ask(b), 429, "rate_limited")


def test_resets_next_utc_day(make_api: Callable[..., Api]) -> None:
    api = make_api(rate_limit_per_day=3)
    api.clock.set(datetime(2026, 11, 1, 23, 59, 50, tzinfo=timezone.utc))
    token = api.signup()
    for _ in range(3):
        api.ask_ok(token)
    check_error(api.ask(token), 429, "rate_limited")
    api.clock.set(datetime(2026, 11, 2, 0, 0, 1, tzinfo=timezone.utc))
    events = api.ask_ok(token)
    assert events[-1][1]["usage"] == {"questions_today": 1, "daily_limit": 3, "resets_at": "2026-11-03T00:00:00Z"}


def test_unconfigured_pipeline_is_503_and_not_counted(make_api: Callable[..., Api]) -> None:
    # A pipeline whose ready() is False (e.g. api backend without ANTHROPIC_API_KEY) must be refused
    # before the stream opens, and must not use up the user's daily questions (CONTRACT 4.5).
    api = make_api(rate_limit_per_day=3)
    token = api.signup()
    api.pipeline.ready = lambda: False  # type: ignore[attr-defined]
    for _ in range(5):
        check_error(api.ask(token), 503, "service_unavailable")
    me = check_json(api.client.get("/v1/me", headers=api.h(token)), 200, "User")
    assert me["usage"]["questions_today"] == 0
    convs = check_json(api.client.get("/v1/conversations", headers=api.h(token)), 200, "ConversationList")
    assert convs["conversations"] == []
    api.pipeline.ready = lambda: True  # type: ignore[attr-defined]
    assert api.ask_ok(token)[-1][0] == "done"
