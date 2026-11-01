"""Stub of the real server, for testing the deployment before the real app exists.

Only used by deploy/test (build arg SERVER_SRC=deploy/test/stub_server). Implements:
  GET  /health          as in CONTRACT 4.1 (really opens both databases)
  POST /v1/auth/signup  minimal: stores the user in the users DB, returns {"token", "user"}
  POST /v1/auth/login   minimal: checks the stored user (lets verify.sh --real be dry-run)
  POST /v1/ask          a fake SSE stream: one event per second for STUB_SSE_SECONDS seconds,
                        so the test can see whether Caddy passes events through unbuffered.
Not secure in any way; never deploy it.
"""

import asyncio
import hashlib
import json
import os
import sqlite3
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

if len(os.environ.get("JWT_SECRET", "")) < 32:  # same rule as the real server (CONTRACT 8)
    raise SystemExit("JWT_SECRET must be set (at least 32 characters)")

USERS_DB = os.environ.get("USERS_DB_PATH", "var/users.sqlite")
GITA_DB = os.environ.get("GITA_DB_PATH", "data/gita.sqlite")

app = FastAPI()


def _init_users_db() -> None:
    os.makedirs(os.path.dirname(USERS_DB) or ".", exist_ok=True)
    con = sqlite3.connect(USERS_DB)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT)")
    con.commit()
    con.close()


_init_users_db()


@app.get("/health")
def health():
    checks = {"users_db": "ok", "verses_db": "ok", "verses": None}
    try:
        con = sqlite3.connect(USERS_DB)
        con.execute("SELECT count(*) FROM users").fetchone()
        con.close()
    except Exception:
        checks["users_db"] = "error"
    try:
        con = sqlite3.connect(f"file:{GITA_DB}?mode=ro", uri=True)
        checks["verses"] = con.execute("SELECT count(*) FROM verses").fetchone()[0]
        con.close()
    except Exception:
        checks["verses_db"] = "error"
    ok = checks["users_db"] == "ok" and checks["verses_db"] == "ok"
    body = {"status": "ok" if ok else "error", "version": "0.0.0-stub", "checks": checks}
    return JSONResponse(body, status_code=200 if ok else 503)


def _pw(email: str, password: str) -> str:
    return hashlib.sha256(f"{email}:{password}".encode()).hexdigest()


@app.post("/v1/auth/signup")
async def signup(request: Request):
    b = await request.json()
    email = b["email"].lower()
    con = sqlite3.connect(USERS_DB)
    try:
        con.execute("ALTER TABLE users ADD COLUMN pw TEXT")
    except sqlite3.OperationalError:
        pass
    uid = "u_" + uuid.uuid4().hex
    con.execute("INSERT INTO users (id, email, pw) VALUES (?, ?, ?)", (uid, email, _pw(email, b["password"])))
    con.commit()
    con.close()
    return JSONResponse({"token": f"stub.{uid}", "user": {"id": uid, "email": email}}, status_code=201)


@app.post("/v1/auth/login")
async def login(request: Request):
    b = await request.json()
    email = b["email"].lower()
    con = sqlite3.connect(USERS_DB)
    row = con.execute("SELECT id FROM users WHERE email=? AND pw=?", (email, _pw(email, b["password"]))).fetchone()
    con.close()
    if not row:
        return JSONResponse({"error": {"code": "invalid_credentials", "message": "Wrong email or password.",
                                       "details": None}}, status_code=401)
    return {"token": f"stub.{row[0]}", "user": {"id": row[0], "email": email}}


@app.post("/v1/ask")
async def ask():
    n = int(os.environ.get("STUB_SSE_SECONDS", "4"))

    async def events():
        yield f"id: 1\nevent: meta\ndata: {json.dumps({'conversation_id': 'c_stub'})}\n\n"
        for i in range(n):
            await asyncio.sleep(1)
            yield f"id: {i + 2}\nevent: text\ndata: {json.dumps({'section': 'other', 'delta': f'part {i} '})}\n\n"
        yield f"id: {n + 2}\nevent: done\ndata: {json.dumps({'message_id': 'm_stub'})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream; charset=utf-8",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
