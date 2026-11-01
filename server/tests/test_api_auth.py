from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import jwt
from conftest import SECRET, Api, check_error, check_json


def test_signup_returns_token_user_and_profile(api: Api) -> None:
    r = api.client.post("/v1/auth/signup", json={"email": "  Meena@Example.COM ", "password": "pw-12345678",
                                                 "language": "ta", "unknown_field": 1})
    body = check_json(r, 201, "AuthResponse")
    user = body["user"]
    assert user["email"] == "meena@example.com"
    assert user["id"].startswith("u_")
    assert user["profile"]["language"] == "ta"
    assert user["profile"]["name"] is None
    assert user["usage"] == {"questions_today": 0, "daily_limit": 30, "resets_at": "2026-11-02T00:00:00Z"}
    claims = jwt.decode(body["token"], SECRET, algorithms=["HS256"], options={"verify_exp": False})
    assert claims["sub"] == user["id"]
    assert claims["exp"] - claims["iat"] == 30 * 86400


def test_signup_default_language_en(api: Api) -> None:
    r = api.client.post("/v1/auth/signup", json={"email": "a@example.com", "password": "12345678"})
    assert check_json(r, 201, "AuthResponse")["user"]["profile"]["language"] == "en"


def test_signup_duplicate_email_409(api: Api) -> None:
    api.signup("dup@example.com")
    r = api.client.post("/v1/auth/signup", json={"email": "DUP@example.com", "password": "another-pass"})
    check_error(r, 409, "email_taken")


def test_signup_validation(api: Api) -> None:
    cases: list[tuple[dict[str, Any], str]] = [
        ({"email": "not-an-email", "password": "12345678"}, "email"),
        ({"email": "a@example.com", "password": "short"}, "password"),
        ({"email": "a@example.com", "password": "x" * 129}, "password"),
        ({"email": "a" * 250 + "@example.com", "password": "12345678"}, "email"),
        ({"email": "a@example.com", "password": "12345678", "language": "fr"}, "language"),
        ({"password": "12345678"}, "email"),
        ({"email": "a@example.com"}, "password"),
        ({"email": 5, "password": "12345678"}, "email"),
    ]
    for body, field in cases:
        err = check_error(api.client.post("/v1/auth/signup", json=body), 400, "invalid_request")
        assert field in err["error"]["details"]["fields"], (body, err)


def test_login_ok_and_wrong_password(api: Api) -> None:
    api.signup("login@example.com", password="right-password")
    r = api.client.post("/v1/auth/login", json={"email": "LOGIN@example.com ", "password": "right-password"})
    body = check_json(r, 200, "AuthResponse")
    assert body["user"]["email"] == "login@example.com"
    check_json(api.client.get("/v1/me", headers=api.h(body["token"])), 200, "User")
    check_error(api.client.post("/v1/auth/login", json={"email": "login@example.com", "password": "wrong-pass"}),
                401, "invalid_credentials")
    check_error(api.client.post("/v1/auth/login", json={"email": "nobody@example.com", "password": "whatever1"}),
                401, "invalid_credentials")
    check_error(api.client.post("/v1/auth/login", json={"email": "login@example.com"}), 400, "invalid_request")


def test_login_timing_unknown_email_similar(make_api: Callable[..., Api]) -> None:
    api = make_api(bcrypt_rounds=10)
    api.signup("t@example.com", password="right-password")

    def timed(email: str) -> float:
        best = 10.0
        for _ in range(3):
            t0 = time.perf_counter()
            api.client.post("/v1/auth/login", json={"email": email, "password": "wrong-password"})
            best = min(best, time.perf_counter() - t0)
        return best

    known, unknown = timed("t@example.com"), timed("nobody@example.com")
    assert unknown > known * 0.5, (known, unknown)  # unknown emails still pay for a bcrypt check


def test_default_bcrypt_cost_is_12(make_settings: Callable[..., Any]) -> None:
    from gita_server.config import Settings
    s = Settings(jwt_secret=SECRET)
    assert s.bcrypt_rounds == 12


def test_me_requires_valid_token(api: Api) -> None:
    token = api.signup()
    check_json(api.client.get("/v1/me", headers=api.h(token)), 200, "User")
    check_error(api.client.get("/v1/me"), 401, "unauthorized")
    check_error(api.client.get("/v1/me", headers={"Authorization": "Bearer garbage"}), 401, "unauthorized")
    check_error(api.client.get("/v1/me", headers={"Authorization": token}), 401, "unauthorized")
    check_error(api.client.get("/v1/me", headers={"Authorization": "Basic abc"}), 401, "unauthorized")
    check_error(api.client.get("/v1/me", headers={"Authorization": "Bearer "}), 401, "unauthorized")
    # tampered payload (signature no longer matches)
    head, payload, sig = token.split(".")
    tampered = ".".join([head, payload[:-2] + ("A" if payload[-2] != "A" else "B") + payload[-1], sig])
    check_error(api.client.get("/v1/me", headers=api.h(tampered)), 401, "unauthorized")
    # signed with another secret
    sub = jwt.decode(token, SECRET, algorithms=["HS256"], options={"verify_exp": False})["sub"]
    other = jwt.encode({"sub": sub, "iat": 1, "exp": 4102444800}, "y" * 40, algorithm="HS256")
    check_error(api.client.get("/v1/me", headers=api.h(other)), 401, "unauthorized")
    # alg none
    none_tok = jwt.encode({"sub": sub, "iat": 1, "exp": 4102444800}, None, algorithm="none")
    check_error(api.client.get("/v1/me", headers=api.h(none_tok)), 401, "unauthorized")
    # valid signature, unknown user
    ghost = jwt.encode({"sub": "u_ghost", "iat": 1, "exp": 4102444800}, SECRET, algorithm="HS256")
    check_error(api.client.get("/v1/me", headers=api.h(ghost)), 401, "unauthorized")
    # missing exp
    noexp = jwt.encode({"sub": sub, "iat": 1}, SECRET, algorithm="HS256")
    check_error(api.client.get("/v1/me", headers=api.h(noexp)), 401, "unauthorized")


def test_expired_token(api: Api) -> None:
    token = api.signup()
    api.clock.set(api.clock.now + timedelta(days=29))
    check_json(api.client.get("/v1/me", headers=api.h(token)), 200, "User")
    api.clock.set(api.clock.now + timedelta(days=2))
    check_error(api.client.get("/v1/me", headers=api.h(token)), 401, "unauthorized")


def test_every_protected_endpoint_needs_auth(api: Api) -> None:
    for method, path in [("GET", "/v1/me"), ("DELETE", "/v1/me"), ("GET", "/v1/profile"), ("PUT", "/v1/profile"),
                         ("DELETE", "/v1/profile"), ("GET", "/v1/conversations"), ("GET", "/v1/conversations/c_x"),
                         ("DELETE", "/v1/conversations/c_x"), ("POST", "/v1/ask"),
                         ("POST", "/v1/messages/m_x/feedback")]:
        check_error(api.client.request(method, path, json={}), 401, "unauthorized")
    # auth is checked before body validation
    check_error(api.client.post("/v1/ask", content=b"{not json"), 401, "unauthorized")


def test_delete_account_removes_data(api: Api) -> None:
    token = api.signup("gone@example.com", password="pw-12345678")
    other = api.signup()
    events = api.ask_ok(token)
    mid = events[-1][1]["message_id"]
    check_json(api.client.post(f"/v1/messages/{mid}/feedback", json={"rating": "down", "comment": "private"},
                               headers=api.h(token)), 200, "FeedbackResponse")
    api.ask_ok(other)
    check_json(api.client.delete("/v1/me", headers=api.h(token)), 204, None)
    check_error(api.client.get("/v1/me", headers=api.h(token)), 401, "unauthorized")
    check_error(api.client.post("/v1/auth/login", json={"email": "gone@example.com", "password": "pw-12345678"}),
                401, "invalid_credentials")
    conn = sqlite3.connect(api.settings.users_db_path)
    try:
        expected = {"users": 1, "profiles": 1, "conversations": 1, "messages": 2, "feedback": 0,
                    "question_usage": 1}
        for table, n in expected.items():
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == n, table
        assert conn.execute("SELECT count(*) FROM messages WHERE text = 'private'").fetchone()[0] == 0
        rows = conn.execute("SELECT user_id, conversation_id, message_id, feedback_comment, feedback_rating, "
                            "outcome, model FROM answer_logs ORDER BY id").fetchall()
        assert len(rows) == 2
        assert rows[0][:4] == (None, None, None, None)  # anonymous metrics only
        assert rows[0][5:] == ("ok", "fake-model")
        assert rows[1][0] is not None
    finally:
        conn.close()
    api.signup("gone@example.com")  # the email is free again
