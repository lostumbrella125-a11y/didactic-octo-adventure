"""End-to-end over real HTTP: uvicorn + devserver (FakePipeline), SSE framing, pings, client disconnect."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from conftest import REPO, SECRET, assert_safe, contract


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    port = _free_port()
    tmp = tmp_path_factory.mktemp("http")
    env = {**os.environ, "JWT_SECRET": SECRET, "USERS_DB_PATH": str(tmp / "users.sqlite"),
           "GITA_DB_PATH": str(REPO / "data" / "gita.sqlite"), "FAKE_PIPELINE_DELAY_S": "1.0", "SSE_PING_S": "0.3",
           "PYTHONPATH": f"{REPO / 'src'}:{REPO / 'server'}:{REPO / 'server' / 'tests'}"}
    with open(tmp / "server.log", "w") as log:
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "devserver:app", "--host", "127.0.0.1",
                                 "--port", str(port)], env=env, cwd=REPO, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                if httpx.get(base + "/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if proc.poll() is not None:
                raise RuntimeError(Path(tmp / "server.log").read_text())
            time.sleep(0.1)
        else:
            raise RuntimeError("server did not start")
        yield base
    finally:
        proc.terminate()
        proc.wait(10)


def _token(base: str, email: str) -> str:
    r = httpx.post(base + "/v1/auth/signup", json={"email": email, "password": "12345678", "language": "kn"})
    assert r.status_code == 201, r.text
    contract.validate("AuthResponse", r.json())
    return str(r.json()["token"])


def test_health_over_http(server: str) -> None:
    r = httpx.get(server + "/health")
    assert r.status_code == 200
    contract.validate("Health", r.json())


def test_sse_stream_over_http(server: str) -> None:
    token = _token(server, "http1@example.com")
    with httpx.stream("POST", server + "/v1/ask", json={"question": "What is my duty?"},
                      headers={"Authorization": f"Bearer {token}", "Accept": "text/event-stream"},
                      timeout=30) as r:
        assert r.status_code == 200
        assert r.headers["content-type"] == "text/event-stream; charset=utf-8"
        assert r.headers["cache-control"] == "no-cache" and r.headers["x-accel-buffering"] == "no"
        first_chunk_at = None
        t0 = time.monotonic()
        raw = ""
        for chunk in r.iter_text():
            if first_chunk_at is None:
                first_chunk_at = time.monotonic() - t0
            raw += chunk
    assert first_chunk_at is not None and first_chunk_at < 0.9  # meta arrives before the (1 s) answer
    assert ": ping\n\n" in raw
    assert_safe(raw)
    events = contract.parse_sse(raw)
    contract.check_stream(events)
    assert [e for e, _ in events][:2] == ["meta", "status"] and events[-1][0] == "done"
    card = next(d["card"] for e, d in events if e == "verse")
    assert card["user_script"]["script"] == "kannada"


def test_disconnect_still_stores_answer(server: str) -> None:
    token = _token(server, "http2@example.com")
    h = {"Authorization": f"Bearer {token}"}
    with httpx.stream("POST", server + "/v1/ask", json={"question": "Leaving early"}, headers=h, timeout=30) as r:
        assert r.status_code == 200
        raw = ""
        for chunk in r.iter_text():
            raw += chunk
            if "event: meta" in raw and "\n\n" in raw:
                break
    meta = contract.parse_sse(raw.split("\n\n")[0] + "\n\n")[0][1]
    cid, mid = meta["conversation_id"], meta["message_id"]
    deadline = time.monotonic() + 10
    conv = None
    while time.monotonic() < deadline:
        conv = httpx.get(f"{server}/v1/conversations/{cid}", headers=h).json()
        if conv.get("message_count") == 2:
            break
        time.sleep(0.2)
    assert conv is not None and conv["message_count"] == 2, conv
    contract.validate("Conversation", conv)
    bot = conv["messages"][1]
    assert bot["id"] == mid and bot["error"] is None and bot["answer"]["cited"] == ["2.47"]
