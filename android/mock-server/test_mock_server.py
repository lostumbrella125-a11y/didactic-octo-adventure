"""Validates every response and SSE stream of mock_server.py against docs/schemas.

    python3 -m pytest android/mock-server/test_mock_server.py -q
"""
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "docs" / "schemas"))

import check_examples as ce  # noqa: E402
import mock_server  # noqa: E402


def start(**kw):
    srv = mock_server.make_server(port=0, delay=0, **kw)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


@pytest.fixture()
def server():
    srv, url = start(rate_limit=4)
    yield url
    srv.shutdown()


def call(base, method, path, body=None, token=None, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            payload = r.read().decode()
            status, headers = r.status, r.headers
    except urllib.error.HTTPError as e:
        payload, status, headers = e.read().decode(), e.code, e.headers
    if raw:
        return status, payload, headers
    return status, (json.loads(payload) if payload else None), headers


def err(status_body, status, code):
    st, body, _ = status_body
    assert st == status, body
    ce.validate("Error", body)
    assert body["error"]["code"] == code


def ask(base, token, question, cid=None):
    st, text, headers = call(base, "POST", "/v1/ask", {"question": question, "conversation_id": cid}, token, raw=True)
    assert st == 200, text
    assert headers["Content-Type"].startswith("text/event-stream")
    events = ce.parse_sse(text)
    ce.check_stream(events)
    return events


def signup(base, email="a@example.com", lang="ta"):
    st, body, _ = call(base, "POST", "/v1/auth/signup", {"email": email, "password": "secret-pass", "language": lang})
    assert st == 201, body
    ce.validate("AuthResponse", body)
    return body["token"], body


def test_public_endpoints(server):
    st, body, _ = call(server, "GET", "/health")
    assert st == 200
    ce.validate("Health", body)
    st, body, _ = call(server, "GET", "/v1/languages")
    assert st == 200
    ce.validate("LanguagesResponse", body)
    assert [lang["code"] for lang in body["languages"]] == ["en", "hi", "ta", "te", "kn", "ml", "mr", "bn", "gu"]


def test_auth_flow(server):
    token, auth = signup(server)
    assert auth["user"]["profile"]["language"] == "ta"
    err(call(server, "POST", "/v1/auth/signup", {"email": "A@example.com", "password": "secret-pass"}), 409, "email_taken")
    err(call(server, "POST", "/v1/auth/signup", {"email": "bad", "password": "x"}), 400, "invalid_request")
    err(call(server, "POST", "/v1/auth/login", {"email": "a@example.com", "password": "wrong-pass"}), 401,
        "invalid_credentials")
    st, body, _ = call(server, "POST", "/v1/auth/login", {"email": "a@example.com", "password": "secret-pass"})
    assert st == 200
    ce.validate("AuthResponse", body)
    st, body, _ = call(server, "GET", "/v1/me", token=token)
    assert st == 200
    ce.validate("User", body)
    err(call(server, "GET", "/v1/me"), 401, "unauthorized")
    err(call(server, "GET", "/v1/me", token="x.y.z"), 401, "unauthorized")


def test_profile(server):
    token, _ = signup(server)
    st, body, _ = call(server, "GET", "/v1/profile", token=token)
    assert st == 200
    ce.validate("Profile", body)
    upd = {"name": "  Meena ", "age_range": "35_44", "about_me": "", "answer_length": "short", "language": "ml"}
    ce.validate("ProfileUpdate", upd)
    st, body, _ = call(server, "PUT", "/v1/profile", upd, token)
    assert st == 200
    ce.validate("Profile", body)
    assert body["name"] == "Meena" and body["about_me"] is None and body["language"] == "ml"
    err(call(server, "PUT", "/v1/profile", {"about_me": "x" * 501}, token), 400, "invalid_request")
    err(call(server, "PUT", "/v1/profile", {"language": "fr"}, token), 400, "invalid_request")
    st, body, _ = call(server, "DELETE", "/v1/profile", token=token)
    assert st == 200
    ce.validate("Profile", body)
    assert body["name"] is None and body["language"] == "ml"


@pytest.mark.parametrize("lang", ["en", "hi", "ta", "te", "kn", "ml", "mr", "bn", "gu"])
def test_ask_stream_every_language(server, lang):
    token, _ = signup(server, f"{lang}@example.com", lang)
    events = ask(server, token, "How do I deal with anger?")
    names = [e for e, _ in events]
    assert names[0] == "meta" and names[1] == "status" and names[-1] == "done"
    done = events[-1][1]
    # Concatenated deltas per section between cards == the text blocks of done.answer (contract 5).
    rebuilt = []
    for ev, d in events:
        if ev == "text":
            if rebuilt and rebuilt[-1]["type"] == "text" and rebuilt[-1]["section"] == d["section"]:
                rebuilt[-1]["markdown"] += d["delta"]
            else:
                rebuilt.append({"type": "text", "section": d["section"], "markdown": d["delta"]})
        elif ev == "verse":
            rebuilt.append({"type": "verse", "card": d["card"]})
    assert rebuilt == done["answer"]["blocks"]
    cards = [d["card"] for e, d in events if e == "verse"]
    assert cards and all(c["meaning_language"] == lang for c in cards)
    if lang in ("en", "hi", "mr"):
        assert all(c["user_script"] is None for c in cards)
    else:
        assert all(c["user_script"]["text"] for c in cards)
    ce.validate("Answer", done["answer"])


def test_conversations_feedback_and_followup(server):
    token, _ = signup(server)
    events = ask(server, token, "How do I deal with anger?")
    meta, done = events[0][1], events[-1][1]
    cid = meta["conversation_id"]
    follow = ask(server, token, "Explain that verse more", cid)
    assert follow[0][1]["conversation_id"] == cid
    st, body, _ = call(server, "GET", "/v1/conversations?limit=50", token=token)
    assert st == 200
    ce.validate("ConversationList", body)
    assert body["conversations"][0]["id"] == cid and body["conversations"][0]["message_count"] == 4
    st, body, _ = call(server, "GET", f"/v1/conversations/{cid}", token=token)
    assert st == 200
    ce.validate("Conversation", body)
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user", "assistant"]
    for m in body["messages"]:
        ce.validate("Message", m)
    st, body, _ = call(server, "POST", f"/v1/messages/{done['message_id']}/feedback",
                       {"rating": "down", "comment": "Too long"}, token)
    assert st == 200
    ce.validate("FeedbackResponse", body)
    err(call(server, "POST", f"/v1/messages/{meta['user_message_id']}/feedback", {"rating": "up"}, token), 404, "not_found")
    st, body, _ = call(server, "GET", f"/v1/conversations/{cid}", token=token)
    assert body["messages"][1]["feedback"] == {"rating": "down", "comment": "Too long"}
    other, _ = signup(server, "b@example.com")
    err(call(server, "GET", f"/v1/conversations/{cid}", token=other), 404, "not_found")
    err(call(server, "POST", "/v1/ask", {"question": "x", "conversation_id": cid}, other), 404, "not_found")
    st, body, _ = call(server, "DELETE", f"/v1/conversations/{cid}", token=token)
    assert st == 204
    err(call(server, "GET", f"/v1/conversations/{cid}", token=token), 404, "not_found")


def test_validation_and_rate_limit(server):
    token, _ = signup(server)
    err(call(server, "POST", "/v1/ask", {"question": "   "}, token), 400, "invalid_request")
    err(call(server, "POST", "/v1/ask", {"question": "x" * 1001}, token), 400, "invalid_request")
    for _ in range(4):
        ask(server, token, "Q")
    st, body, headers = call(server, "POST", "/v1/ask", {"question": "Q"}, token)
    err((st, body, headers), 429, "rate_limited")
    assert body["error"]["details"]["limit"] == 4
    assert int(headers["Retry-After"]) > 0
    st, me, _ = call(server, "GET", "/v1/me", token=token)
    assert me["usage"]["questions_today"] == 4


@pytest.mark.parametrize("code", ["pipeline_failed", "service_unavailable", "timeout"])
def test_sse_error_modes(server, code):
    token, _ = signup(server)
    events = ask(server, token, f"!error:{code} please")
    assert events[-1][0] == "error" and events[-1][1]["code"] == code
    cid = events[0][1]["conversation_id"]
    st, body, _ = call(server, "GET", f"/v1/conversations/{cid}", token=token)
    ce.validate("Conversation", body)
    assert body["messages"][1]["error"] == code and body["messages"][1]["answer"] is None


def test_global_sse_error_flag():
    srv, url = start(sse_error="timeout")
    try:
        token, _ = signup(url)
        events = ask(url, token, "anything")
        assert events[-1] == ("error", {"code": "timeout", "message": mock_server.SSE_ERRORS["timeout"]})
    finally:
        srv.shutdown()


def test_http_error_hooks_and_delete_account(server):
    token, _ = signup(server)
    err(call(server, "POST", "/v1/ask", {"question": "!http500"}, token), 500, "server_error")
    err(call(server, "POST", "/v1/ask", {"question": "!http503"}, token), 503, "service_unavailable")
    err(call(server, "GET", "/v1/nope", token=token), 404, "not_found")
    st, _, _ = call(server, "DELETE", "/v1/me", token=token)
    assert st == 204
    err(call(server, "GET", "/v1/me", token=token), 401, "unauthorized")
    err(call(server, "POST", "/v1/auth/login", {"email": "a@example.com", "password": "secret-pass"}), 401,
        "invalid_credentials")


def test_fixture_cards_match_contract_example():
    """The 2.47 Tamil card the mock serves equals docs/schemas/examples/VerseCard.json except prose."""
    ex = json.loads((HERE.parent.parent / "docs/schemas/examples/VerseCard.json").read_text())
    _, answer, _ = mock_server.build_answer("ta", ["2.47"])
    card = next(b["card"] for b in answer["blocks"] if b["type"] == "verse")
    for k in ("id", "sanskrit", "iast", "user_script", "translation", "translator", "speaker", "addressee"):
        assert card[k] == ex[k], k
