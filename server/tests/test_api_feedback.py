from __future__ import annotations

import sqlite3

from conftest import Api, check_error, check_json


def _log_feedback(api: Api, mid: str) -> tuple[str | None, str | None]:
    conn = sqlite3.connect(api.settings.users_db_path)
    try:
        row = conn.execute("SELECT feedback_rating, feedback_comment FROM answer_logs WHERE message_id = ?",
                           (mid,)).fetchone()
    finally:
        conn.close()
    return row[0], row[1]


def test_feedback_up_down_comment_replace(api: Api) -> None:
    token = api.signup()
    events = api.ask_ok(token)
    mid, cid = events[-1][1]["message_id"], events[0][1]["conversation_id"]
    url = f"/v1/messages/{mid}/feedback"
    body = check_json(api.client.post(url, json={"rating": "up"}, headers=api.h(token)), 200, "FeedbackResponse")
    assert body == {"message_id": mid, "rating": "up", "comment": None}
    assert _log_feedback(api, mid) == ("up", None)
    body = check_json(api.client.post(url, json={"rating": "down", "comment": " Didn't answer my question "},
                                      headers=api.h(token)), 200, "FeedbackResponse")
    assert body == {"message_id": mid, "rating": "down", "comment": "Didn't answer my question"}
    assert _log_feedback(api, mid) == ("down", "Didn't answer my question")
    conv = check_json(api.client.get(f"/v1/conversations/{cid}", headers=api.h(token)), 200, "Conversation")
    assert conv["messages"][1]["feedback"] == {"rating": "down", "comment": "Didn't answer my question"}
    assert conv["messages"][0]["feedback"] is None
    # replace again, clearing the comment
    check_json(api.client.post(url, json={"rating": "up", "comment": None}, headers=api.h(token)),
               200, "FeedbackResponse")
    assert _log_feedback(api, mid) == ("up", None)
    conn = sqlite3.connect(api.settings.users_db_path)
    assert conn.execute("SELECT count(*) FROM feedback").fetchone()[0] == 1
    conn.close()


def test_feedback_404s(api: Api) -> None:
    a, b = api.signup(), api.signup()
    events = api.ask_ok(a)
    mid, user_mid = events[-1][1]["message_id"], events[0][1]["user_message_id"]
    check_error(api.client.post(f"/v1/messages/{mid}/feedback", json={"rating": "up"}, headers=api.h(b)),
                404, "not_found")
    check_error(api.client.post(f"/v1/messages/{user_mid}/feedback", json={"rating": "up"}, headers=api.h(a)),
                404, "not_found")
    check_error(api.client.post("/v1/messages/m_nope/feedback", json={"rating": "up"}, headers=api.h(a)),
                404, "not_found")
    assert _log_feedback(api, mid) == (None, None)


def test_feedback_validation(api: Api) -> None:
    token = api.signup()
    mid = api.ask_ok(token)[-1][1]["message_id"]
    url = f"/v1/messages/{mid}/feedback"
    for body in ({}, {"rating": "meh"}, {"rating": "up", "comment": "c" * 1001}, {"rating": None}):
        err = check_error(api.client.post(url, json=body, headers=api.h(token)), 400, "invalid_request")
        assert err["error"]["details"]["fields"]


def test_feedback_on_failed_answer(api: Api) -> None:
    token = api.signup()
    api.pipeline.mode = "error"
    mid = api.ask_ok(token)[0][1]["message_id"]
    body = check_json(api.client.post(f"/v1/messages/{mid}/feedback", json={"rating": "down"}, headers=api.h(token)),
                      200, "FeedbackResponse")
    assert body["rating"] == "down"
    assert _log_feedback(api, mid) == ("down", None)
