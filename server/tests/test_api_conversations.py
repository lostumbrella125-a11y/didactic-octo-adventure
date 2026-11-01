from __future__ import annotations

from collections.abc import Callable

from conftest import Api, check_error, check_json


def test_ask_creates_conversation_and_messages(api: Api) -> None:
    token = api.signup(language="ta")
    events = api.ask_ok(token, "How do I stop worrying about results?")
    meta, done = events[0][1], events[-1][1]
    cid = meta["conversation_id"]
    conv = check_json(api.client.get(f"/v1/conversations/{cid}", headers=api.h(token)), 200, "Conversation")
    assert conv["title"] == "How do I stop worrying about results?"
    assert conv["message_count"] == 2
    user_msg, bot_msg = conv["messages"]
    assert user_msg["id"] == meta["user_message_id"] and user_msg["role"] == "user"
    assert user_msg["text"] == "How do I stop worrying about results?" and user_msg["answer"] is None
    assert user_msg["language"] == "ta" and user_msg["error"] is None and user_msg["feedback"] is None
    assert bot_msg["id"] == meta["message_id"] == done["message_id"]
    assert bot_msg["role"] == "assistant" and bot_msg["error"] is None
    assert bot_msg["answer"] == done["answer"]
    assert bot_msg["text"] == done["text"]
    assert conv["last_message_preview"] is not None and len(conv["last_message_preview"]) <= 140
    assert "*" not in conv["last_message_preview"]


def test_title_cut_to_80(api: Api) -> None:
    token = api.signup()
    q = "word " * 60
    cid = api.ask_ok(token, q)[0][1]["conversation_id"]
    conv = check_json(api.client.get(f"/v1/conversations/{cid}", headers=api.h(token)), 200, "Conversation")
    assert len(conv["title"]) <= 80
    assert conv["messages"][0]["text"] == q.strip()


def test_follow_up_and_history(make_api: Callable[..., Api]) -> None:
    api = make_api(history_turns=2)
    token = api.signup()
    cid = api.ask_ok(token, "Q1")[0][1]["conversation_id"]
    assert api.pipeline.requests[-1].history == []
    assert api.ask_ok(token, "Q2", cid)[0][1]["conversation_id"] == cid
    h = api.pipeline.requests[-1].history
    assert [t.question for t in h] == ["Q1"]
    assert h[0].answer_placeholder.startswith("Yes, the Gita addresses this (answer 1)")
    assert "{{verse:2.47}}" in h[0].answer_placeholder
    # a failed turn is not part of the history
    api.pipeline.mode = "error"
    assert api.ask_ok(token, "Q3 fails", cid)[-1][0] == "error"
    api.pipeline.mode = "ok"
    api.ask_ok(token, "Q4", cid)
    h = api.pipeline.requests[-1].history
    assert [t.question for t in h] == ["Q1", "Q2"]  # oldest first, failed Q3 skipped
    api.ask_ok(token, "Q5", cid)
    h = api.pipeline.requests[-1].history
    assert [t.question for t in h] == ["Q2", "Q4"]  # capped at HISTORY_TURNS=2
    assert "(answer 4)" in h[1].answer_placeholder
    # a new conversation starts with empty history
    api.ask_ok(token, "Other")
    assert api.pipeline.requests[-1].history == []
    conv = check_json(api.client.get(f"/v1/conversations/{cid}", headers=api.h(token)), 200, "Conversation")
    assert conv["message_count"] == 10
    failed = conv["messages"][5]
    assert failed["role"] == "assistant" and failed["answer"] is None and failed["error"] == "pipeline_failed"
    assert failed["text"] == "Sorry, something went wrong while answering. Please try again."


def test_default_history_is_10(api: Api) -> None:
    token = api.signup()
    cid = api.ask_ok(token, "Q0")[0][1]["conversation_id"]
    for i in range(1, 12):
        api.ask_ok(token, f"Q{i}", cid)
    h = api.pipeline.requests[-1].history
    assert [t.question for t in h] == [f"Q{i}" for i in range(1, 11)]


def test_other_users_conversation_is_404(api: Api) -> None:
    a, b = api.signup(), api.signup()
    events = api.ask_ok(a)
    cid = events[0][1]["conversation_id"]
    check_error(api.client.get(f"/v1/conversations/{cid}", headers=api.h(b)), 404, "not_found")
    check_error(api.client.delete(f"/v1/conversations/{cid}", headers=api.h(b)), 404, "not_found")
    check_error(api.ask(b, "follow up", cid), 404, "not_found")
    check_error(api.client.get("/v1/conversations/c_nope", headers=api.h(a)), 404, "not_found")
    lst = check_json(api.client.get("/v1/conversations", headers=api.h(b)), 200, "ConversationList")
    assert lst == {"conversations": [], "next_before": None}


def test_list_pagination_newest_first(api: Api) -> None:
    token = api.signup()
    cids = [api.ask_ok(token, f"Question {i}")[0][1]["conversation_id"] for i in range(5)]
    # updating the oldest moves it to the top
    api.ask_ok(token, "follow", cids[0])
    expected = [cids[0], cids[4], cids[3], cids[2], cids[1]]
    page1 = check_json(api.client.get("/v1/conversations?limit=2", headers=api.h(token)), 200, "ConversationList")
    assert [c["id"] for c in page1["conversations"]] == expected[:2]
    assert page1["next_before"] == page1["conversations"][-1]["updated_at"]
    page2 = check_json(api.client.get("/v1/conversations", params={"limit": 2, "before": page1["next_before"]},
                                      headers=api.h(token)), 200, "ConversationList")
    assert [c["id"] for c in page2["conversations"]] == expected[2:4]
    page3 = check_json(api.client.get("/v1/conversations", params={"limit": 2, "before": page2["next_before"]},
                                      headers=api.h(token)), 200, "ConversationList")
    assert [c["id"] for c in page3["conversations"]] == expected[4:]
    assert page3["next_before"] is None
    full = check_json(api.client.get("/v1/conversations", headers=api.h(token)), 200, "ConversationList")
    assert len(full["conversations"]) == 5 and full["next_before"] is None
    top = full["conversations"][0]
    assert top["message_count"] == 4 and top["title"] == "Question 0"


def test_list_param_validation(api: Api) -> None:
    token = api.signup()
    for q in ("limit=0", "limit=101", "limit=abc", "before=yesterday"):
        err = check_error(api.client.get(f"/v1/conversations?{q}", headers=api.h(token)), 400, "invalid_request")
        assert err["error"]["details"]["fields"], err


def test_delete_conversation(api: Api) -> None:
    token = api.signup()
    cid = api.ask_ok(token)[0][1]["conversation_id"]
    check_json(api.client.delete(f"/v1/conversations/{cid}", headers=api.h(token)), 204, None)
    check_error(api.client.get(f"/v1/conversations/{cid}", headers=api.h(token)), 404, "not_found")
    check_error(api.client.delete(f"/v1/conversations/{cid}", headers=api.h(token)), 404, "not_found")
    check_error(api.ask(token, "follow", cid), 404, "not_found")
