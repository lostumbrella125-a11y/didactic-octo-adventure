from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import REPO, SECRET, Api, check_error, check_json
from fake_pipeline import SECRET as PIPE_SECRET
from fastapi.testclient import TestClient
from gita_server.app import create_app
from gita_server.config import ConfigError, Settings


def test_health_ok(api: Api) -> None:
    body = check_json(api.client.get("/health"), 200, "Health")
    assert body == {"status": "ok", "version": "1.0.0", "checks": {"users_db": "ok", "verses_db": "ok", "verses": 700}}


def test_health_503_when_verse_db_missing(make_api: Callable[..., Api], tmp_path: Path) -> None:
    api = make_api(gita_db_path=str(tmp_path / "missing.sqlite"))
    body = check_json(api.client.get("/health"), 503, "Health")
    assert body["status"] == "error" and body["checks"]["verses_db"] == "error"
    assert body["checks"]["users_db"] == "ok"
    assert not (tmp_path / "missing.sqlite").exists()  # opened read-only: never created


def test_health_503_when_users_db_broken(api: Api) -> None:
    Path(api.settings.users_db_path).unlink()
    Path(api.settings.users_db_path).mkdir()  # can't be opened as a database any more
    body = check_json(api.client.get("/health"), 503, "Health")
    assert body["checks"]["users_db"] == "error" and body["checks"]["verses_db"] == "ok"


def test_languages(api: Api) -> None:
    body = check_json(api.client.get("/v1/languages"), 200, "LanguagesResponse")
    example = (REPO / "docs" / "schemas" / "examples" / "LanguagesResponse.json").read_text()
    assert body == json.loads(example)  # the section 2 table, in order


def test_unknown_route_404_and_405(api: Api) -> None:
    check_error(api.client.get("/nope"), 404, "not_found")
    check_error(api.client.get("/v1/unknown/thing"), 404, "not_found")
    r = api.client.get("/v1/ask")
    check_error(r, 405, "invalid_request")
    assert "POST" in r.headers.get("allow", "")
    check_error(api.client.put("/health"), 405, "invalid_request")


def test_oversize_body_413(api: Api) -> None:
    token = api.signup()
    big = b'{"question": "' + b"x" * (70 * 1024) + b'"}'
    r = api.client.post("/v1/ask", content=big, headers={**api.h(token), "Content-Type": "application/json"})
    check_error(r, 413, "invalid_request")
    # chunked body without Content-Length
    def chunks() -> Any:
        for _ in range(70):
            yield b"x" * 1024
    r = api.client.post("/v1/auth/signup", content=chunks())
    check_error(r, 413, "invalid_request")
    me = check_json(api.client.get("/v1/me", headers=api.h(token)), 200, "User")
    assert me["usage"]["questions_today"] == 0


def test_invalid_json_and_non_object(api: Api) -> None:
    for content in (b"{bad", b"", b"[]", b"null", b"\xff\xfe"):
        err = check_error(api.client.post("/v1/auth/signup", content=content), 400, "invalid_request")
        assert "body" in err["error"]["details"]["fields"]


def test_unhandled_exception_500(make_settings: Callable[..., Settings], caplog: pytest.LogCaptureFixture) -> None:
    app = create_app(make_settings())

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError(PIPE_SECRET)

    with TestClient(app, raise_server_exceptions=False) as client:
        r = client.get("/boom")
    body = check_error(r, 500, "server_error")
    assert body["error"]["details"] is None
    rid = r.headers["x-request-id"]
    logged = [rec for rec in caplog.records if getattr(rec, "request_id", None) == rid and rec.exc_info]
    assert logged, "exception must be logged with the request id"


def test_store_failure_is_500_safe(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    import sqlite3
    token = api.signup()
    svc = api.client.app.state.services  # type: ignore[attr-defined]

    def broken(*a: Any, **k: Any) -> Any:
        raise sqlite3.OperationalError("no such table: secret_sqlite_table at /var/lib/x")

    monkeypatch.setattr(svc.store, "profile", broken)
    r = api.client.get("/v1/profile", headers=api.h(token))
    check_error(r, 500, "server_error")
    assert "secret_sqlite_table" not in r.text


def test_request_id_on_every_response(api: Api) -> None:
    for r in (api.client.get("/health"), api.client.get("/nope"), api.client.get("/v1/me"),
              api.client.get("/v1/languages")):
        assert len(r.headers["x-request-id"]) == 32


def test_settings_refuse_bad_jwt_secret() -> None:
    with pytest.raises(ConfigError):
        Settings(jwt_secret="")
    with pytest.raises(ConfigError):
        Settings(jwt_secret="x" * 31)
    with pytest.raises(ConfigError):
        Settings.from_env({})
    with pytest.raises(ConfigError):
        Settings.from_env({"JWT_SECRET": SECRET, "RATE_LIMIT_PER_DAY": "abc"})
    s = Settings.from_env({"JWT_SECRET": SECRET, "RATE_LIMIT_PER_DAY": "5", "PIPELINE_TIMEOUT_S": "9.5",
                           "HISTORY_TURNS": "4", "JWT_TTL_DAYS": "7", "USERS_DB_PATH": "/tmp/u.sqlite",
                           "GITA_DB_PATH": "/tmp/g.sqlite", "LOG_LEVEL": "debug", "CORS_ORIGINS": "https://a, https://b"})
    assert (s.rate_limit_per_day, s.pipeline_timeout_s, s.history_turns, s.jwt_ttl_days) == (5, 9.5, 4, 7)
    assert (s.users_db_path, s.gita_db_path, s.log_level) == ("/tmp/u.sqlite", "/tmp/g.sqlite", "DEBUG")
    assert s.cors_origins == ["https://a", "https://b"]
    d = Settings.from_env({"JWT_SECRET": SECRET})
    assert (d.rate_limit_per_day, d.pipeline_timeout_s, d.history_turns, d.jwt_ttl_days) == (30, 120.0, 10, 30)
    assert (d.users_db_path, d.gita_db_path, d.cors_origins) == ("var/users.sqlite", "data/gita.sqlite", [])


def test_uvicorn_refuses_to_start_without_secret(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k != "JWT_SECRET"}
    env.update(PYTHONPATH=f"{REPO / 'src'}:{REPO / 'server'}", USERS_DB_PATH=str(tmp_path / "u.sqlite"),
               JWT_SECRET="too-short")
    p = subprocess.run([sys.executable, "-m", "uvicorn", "gita_server.app:app", "--port", "0"], env=env,
                       cwd=REPO, capture_output=True, text=True, timeout=30, check=False)
    assert p.returncode != 0
    assert "JWT_SECRET" in p.stdout + p.stderr


def test_cors_headers_only_when_configured(make_api: Callable[..., Api]) -> None:
    api = make_api()
    r = api.client.get("/health", headers={"Origin": "https://app.example"})
    assert "access-control-allow-origin" not in r.headers
    api2 = make_api(cors_origins=["https://app.example"])
    r = api2.client.get("/health", headers={"Origin": "https://app.example"})
    assert r.headers["access-control-allow-origin"] == "https://app.example"
