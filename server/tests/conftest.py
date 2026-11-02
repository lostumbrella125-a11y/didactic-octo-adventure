from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for p in (REPO / "src", REPO / "server", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from fake_pipeline import FakePipeline
from gita_server.app import create_app
from gita_server.config import Settings

_spec = importlib.util.spec_from_file_location("contract_check", REPO / "docs" / "schemas" / "check_examples.py")
assert _spec and _spec.loader
contract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(contract)

SECRET = "x" * 40
FORBIDDEN = ("Traceback", 'File "', "RuntimeError", "ValueError", "KeyError", "TypeError", "Exception",
             "SECRET-INTERNAL", "sqlite", "/etc/passwd", "sk-ant")


class FakeClock:
    """Starts at a fixed time; every call advances 1 ms so stored timestamps stay unique and ordered."""

    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2026, 11, 1, 18, 30, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(milliseconds=1)
        return self.now

    def set(self, dt: datetime) -> None:
        self.now = dt


def assert_safe(text: str) -> None:
    for bad in FORBIDDEN:
        assert bad not in text, f"response leaks {bad!r}: {text[:500]}"


def check_json(resp: Any, status: int, schema: str | None) -> Any:
    """Assert status, safe body, X-Request-Id, and validate the JSON body against a contract $def."""
    assert resp.status_code == status, (resp.status_code, resp.text)
    assert resp.headers.get("x-request-id")
    assert_safe(resp.text)
    if schema is None:
        assert resp.content == b""
        return None
    body = resp.json()
    contract.validate(schema, body)
    return body


def check_error(resp: Any, status: int, code: str) -> dict[str, Any]:
    body = check_json(resp, status, "Error")
    assert body["error"]["code"] == code, body
    return body  # type: ignore[no-any-return]


def stream_events(resp: Any) -> list[tuple[str, dict[str, Any]]]:
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "text/event-stream; charset=utf-8"
    assert resp.headers["cache-control"] == "no-cache"
    assert resp.headers["x-accel-buffering"] == "no"
    assert resp.headers.get("x-request-id")
    assert_safe(resp.text)
    events = contract.parse_sse(resp.text)
    contract.check_stream(events)
    return events  # type: ignore[no-any-return]


class Api:
    """Thin helper around TestClient."""

    def __init__(self, client: TestClient, pipeline: FakePipeline, clock: FakeClock, settings: Settings) -> None:
        self.client = client
        self.pipeline = pipeline
        self.clock = clock
        self.settings = settings
        self._n = 0

    def signup(self, email: str | None = None, password: str = "correct horse", language: str = "en") -> str:
        self._n += 1
        email = email or f"user{self._n}@example.com"
        r = self.client.post("/v1/auth/signup", json={"email": email, "password": password, "language": language})
        body = check_json(r, 201, "AuthResponse")
        return body["token"]  # type: ignore[no-any-return]

    @staticmethod
    def h(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def ask(self, token: str, question: str = "How do I deal with anger?",
            conversation_id: str | None = None) -> Any:
        return self.client.post("/v1/ask", json={"question": question, "conversation_id": conversation_id},
                                headers=self.h(token))

    def ask_ok(self, token: str, question: str = "How do I deal with anger?",
               conversation_id: str | None = None) -> list[tuple[str, dict[str, Any]]]:
        return stream_events(self.ask(token, question, conversation_id))


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def make_settings(tmp_path: Path, clock: FakeClock) -> Callable[..., Settings]:
    def make(**kw: Any) -> Settings:
        base: dict[str, Any] = {"jwt_secret": SECRET, "users_db_path": str(tmp_path / "users.sqlite"),
                                "gita_db_path": str(REPO / "data" / "gita.sqlite"), "bcrypt_rounds": 4,
                                "clock": clock, "log_level": "DEBUG"}
        base.update(kw)
        return Settings(**base)
    return make


@pytest.fixture
def pipeline() -> FakePipeline:
    return FakePipeline()


@pytest.fixture
def make_api(make_settings: Callable[..., Settings], pipeline: FakePipeline,
             clock: FakeClock) -> Iterator[Callable[..., Api]]:
    clients: list[TestClient] = []

    def make(**kw: Any) -> Api:
        settings = make_settings(**kw)
        client = TestClient(create_app(settings, pipeline), raise_server_exceptions=False)
        client.__enter__()
        clients.append(client)
        return Api(client, pipeline, clock, settings)

    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def api(make_api: Callable[..., Api]) -> Api:
    return make_api()


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)
