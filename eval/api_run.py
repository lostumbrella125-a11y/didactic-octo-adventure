#!/usr/bin/env python3
"""Run an eval question file through the real HTTP API (docs/CONTRACT.md sections 4-5).

    python3 eval/api_run.py --base-url http://localhost:8000 \
        --questions eval/questions.json --out eval/results/run-2026-11-02-api.json \
        --workers 4 [--users-db var/users.sqlite] [--run-a-from eval/results/run-2026-11-01-r3.json]

    python3 eval/api_run.py --base-url http://localhost:8000 \
        --questions eval/multilingual/questions.ta.json --out eval/results/ml/run-ta.json

Per question: a new conversation (POST /v1/ask with conversation_id null), the SSE stream read
and checked with docs/schemas/check_examples.check_stream, every event recorded, time to first
status / first text-or-verse event / done, the final Answer blocks, errors.

Users: by default a fresh eval user is signed up (POST /v1/auth/signup with a random
@example.com address); when its daily question limit is used up (429 rate_limited, or the
signup's usage.daily_limit) another fresh user is signed up, so a 50-question run works under
the default limit of 30 per user per day. With --email/--password the runner logs in instead
(and signs up that account if login fails with invalid_credentials and --signup-if-missing).
The profile language is set with PUT /v1/profile before the first question of each user. The
question file's `language` field (default en, override with --language) is the profile language;
a run must use one language. Hinglish files carry language "hi" and eval_language "hi-Latn".

Output (compatible with eval/score.py's input): {"run_id", "run_date", "settings", "questions":
[{"id", "type", "question", "language", "eval_language", "run_a": {...}, "run_b": {...}}]}.
run_b.answer is the answer in placeholder form, reconstructed from done.answer.blocks:
  verse block  -> {{verse:ID}} followed by the card's meaning line (if any) as its own paragraph
  text block   -> its markdown unchanged, except that an inline quote “text” (ID) whose text is
                  an exact (whitespace-normalised) substring of verse ID's stored text becomes
                  {{quote:ID|text}} again (that is how the renderer produced it). Any other quoted
                  span is left as is, so score.py checks it like any other quote in the prose.
run_b.blocks / run_b.events keep the raw API output. run_b.metrics has the client wall time and,
with --users-db, the server's per-answer log (tokens, cost, tool calls; CONTRACT section 8).

Run A (retrieval only) is not part of the API. score.py needs a run_a.top10 per question, so:
  --run-a none        (default) run_a.top10 = [] and settings.run_a.computed = false. Run A
                      metrics in the score file are then meaningless; Run B metrics are fine.
  --run-a-from FILE   copy each question's run_a from an earlier results file (by base id),
                      e.g. eval/results/run-2026-11-01-r3.json (retrieval doesn't go through the API).
  --run-a local       compute it here with gita_search.core.GitaSearch().hybrid_search(question,
                      limit=10) (query rewriting per GITA_REWRITE; needs fastembed and, with
                      rewriting on, a model).
"""
from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs" / "schemas"))
from check_examples import check_stream, parse_sse

DEFAULT_GITA_DB = ROOT / "data" / "gita.sqlite"
VERSE_TEXT_FIELDS = ("translation", "transliteration", "sanskrit")
INLINE_QUOTE_RE = re.compile(r"“([^”]+)”\s*\(\s*(\d{1,2}\.\d{1,3})\s*\)")


class ApiError(Exception):
    def __init__(self, status: int, body, headers=None):
        self.status, self.body, self.headers = status, body, headers or {}
        code = body.get("error", {}).get("code") if isinstance(body, dict) else None
        self.code = code
        super().__init__(f"HTTP {status} {code or ''}".strip())


# ------------------------------------------------------------------ HTTP
class Api:
    def __init__(self, base_url: str, timeout: float = 180.0):
        u = urllib.parse.urlsplit(base_url.rstrip("/"))
        self.scheme, self.netloc, self.prefix = u.scheme, u.netloc, u.path
        self.timeout = timeout

    def _conn(self):
        cls = http.client.HTTPSConnection if self.scheme == "https" else http.client.HTTPConnection
        return cls(self.netloc, timeout=self.timeout)

    def request(self, method: str, path: str, body=None, token: str | None = None):
        conn = self._conn()
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            conn.request(method, self.prefix + path, body=data, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            try:
                parsed = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                parsed = {"raw": raw.decode("utf-8", "replace")[:500]}
            if resp.status >= 300:
                raise ApiError(resp.status, parsed, dict(resp.getheaders()))
            return parsed
        finally:
            conn.close()

    def ask_stream(self, token: str, question: str, language: str):
        """POST /v1/ask. Returns (status, headers, events_with_times, error_body, t0).
        events_with_times: list of (event, data, seconds_since_request)."""
        conn = self._conn()
        body = json.dumps({"question": question, "conversation_id": None}).encode()
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream",
                   "Accept-Language": language, "Authorization": f"Bearer {token}"}
        t0 = time.monotonic()
        try:
            conn.request("POST", self.prefix + "/v1/ask", body=body, headers=headers)
            resp = conn.getresponse()
            hdrs = {k.lower(): v for k, v in resp.getheaders()}
            if resp.status != 200:
                raw = resp.read()
                try:
                    err = json.loads(raw) if raw else None
                except json.JSONDecodeError:
                    err = {"raw": raw.decode("utf-8", "replace")[:500]}
                return resp.status, hdrs, [], err, t0
            events, frame = [], []
            while True:
                line = resp.readline()
                if not line:
                    break
                s = line.decode("utf-8").rstrip("\r\n")
                if s == "":
                    if frame:
                        for ev, data in parse_sse("\n".join(frame)):
                            events.append((ev, data, time.monotonic() - t0))
                        frame = []
                        if events and events[-1][0] in ("done", "error"):
                            break
                    continue
                frame.append(s)
            if frame:
                for ev, data in parse_sse("\n".join(frame)):
                    events.append((ev, data, time.monotonic() - t0))
            return 200, hdrs, events, None, t0
        finally:
            conn.close()


# ------------------------------------------------------------------ users
class UserPool:
    """Hands out auth tokens. Fresh mode signs up new users when the daily limit is reached."""

    def __init__(self, api: Api, language: str, email: str | None = None, password: str | None = None,
                 signup_if_missing: bool = False, tag: str = "eval"):
        self.api, self.language = api, language
        self.email, self.password, self.signup_if_missing = email, password, signup_if_missing
        self.tag = re.sub(r"[^a-z0-9-]", "-", tag.lower())[:40] or "eval"
        self.lock = threading.Lock()
        self.current: dict | None = None
        self.users: list[dict] = []

    def _setup(self, token: str):
        self.api.request("PUT", "/v1/profile", {"language": self.language}, token=token)

    def _new_user(self) -> dict:
        if self.email:
            try:
                auth = self.api.request("POST", "/v1/auth/login", {"email": self.email, "password": self.password})
            except ApiError as e:
                if e.code == "invalid_credentials" and self.signup_if_missing:
                    auth = self.api.request("POST", "/v1/auth/signup", {"email": self.email, "password": self.password,
                                                                       "language": self.language})
                else:
                    raise
            mode = "login"
        else:
            email = f"{self.tag}-{secrets.token_hex(5)}@example.com"
            password = secrets.token_urlsafe(18)
            auth = self.api.request("POST", "/v1/auth/signup", {"email": email, "password": password,
                                                               "language": self.language})
            mode = "signup"
        token = auth["token"]
        self._setup(token)
        usage = (auth.get("user") or {}).get("usage") or {}
        limit = usage.get("daily_limit")
        used = usage.get("questions_today") or 0
        u = {"email": auth["user"]["email"], "user_id": auth["user"]["id"], "mode": mode, "token": token,
             "remaining": (limit - used) if isinstance(limit, int) else None, "asked": 0, "exhausted": False}
        self.users.append(u)
        return u

    def acquire(self) -> dict:
        with self.lock:
            u = self.current
            if u is None or u["exhausted"] or (u["remaining"] is not None and u["remaining"] <= 0):
                if u is not None and self.email:
                    return u  # a fixed account: keep using it, the server answers 429
                u = self.current = self._new_user()
            if u["remaining"] is not None:
                u["remaining"] -= 1
            u["asked"] += 1
            return u

    def exhausted(self, u: dict) -> bool:
        """Mark `u` as out of questions; True if a retry with a new user makes sense."""
        with self.lock:
            u["exhausted"] = True
            return not self.email


def public_users(pool: UserPool) -> list[dict]:
    return [{k: v for k, v in u.items() if k not in ("token",)} for u in pool.users]


# ------------------------------------------------------------------ verses / placeholders
def load_verses(db_path: Path) -> dict[str, dict]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return {r["id"]: dict(r) for r in con.execute("SELECT * FROM verses")}
    finally:
        con.close()


def _ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def unrender_quotes(md: str, verses: dict) -> str:
    def sub(m: re.Match) -> str:
        text, vid = m.group(1), m.group(2)
        v = verses.get(vid)
        if v and _ws(text) and any(_ws(text) in _ws(v.get(f, "")) for f in VERSE_TEXT_FIELDS):
            return f"{{{{quote:{vid}|{text}}}}}"
        return m.group(0)
    return INLINE_QUOTE_RE.sub(sub, md)


def placeholder_answer(blocks: list[dict], verses: dict) -> str:
    parts = []
    for b in blocks or []:
        if b.get("type") == "verse":
            card = b.get("card") or {}
            parts.append(f"{{{{verse:{card.get('id')}}}}}")
            if card.get("meaning"):
                parts.append(card["meaning"].strip())
        elif b.get("type") == "text":
            md = unrender_quotes(b.get("markdown") or "", verses).strip()
            if md:
                parts.append(md)
    return "\n\n".join(parts) + ("\n" if parts else "")


def rendered_text(blocks: list[dict]) -> str:
    """Text blocks and meaning lines as the user reads them (verse cards shown as [verse ID])."""
    parts = []
    for b in blocks or []:
        if b.get("type") == "verse":
            c = b.get("card") or {}
            parts.append(f"[verse {c.get('id')}]" + (f"\n{c['meaning'].strip()}" if c.get("meaning") else ""))
        elif b.get("type") == "text" and (b.get("markdown") or "").strip():
            parts.append(b["markdown"].strip())
    return "\n\n".join(parts)


def deltas_match_done(events: list, blocks: list[dict]) -> bool:
    """CONTRACT 5: concatenated deltas between cards == the text blocks' markdown."""
    streamed: list[tuple] = []
    for ev, d, *_ in events:
        if ev == "text":
            if streamed and streamed[-1][0] == "text" and streamed[-1][1] == d["section"]:
                streamed[-1] = ("text", d["section"], streamed[-1][2] + d["delta"])
            else:
                streamed.append(("text", d["section"], d["delta"]))
        elif ev == "verse":
            streamed.append(("verse", (d.get("card") or {}).get("id"), None))
    done = [("text", b.get("section"), b.get("markdown")) if b.get("type") == "text"
            else ("verse", (b.get("card") or {}).get("id"), None) for b in blocks or []]
    return streamed == done


# ------------------------------------------------------------------ answer logs (users DB)
TOKEN_KEYS = {"input": ("input", "input_tokens", "tokens_input"), "output": ("output", "output_tokens", "tokens_output"),
              "cache_read": ("cache_read", "cache_read_input_tokens", "tokens_cache_read"),
              "cache_creation": ("cache_creation", "cache_creation_input_tokens", "tokens_cache_creation")}


def _maybe_json(v):
    if isinstance(v, (bytes, str)):
        try:
            return json.loads(v)
        except (json.JSONDecodeError, TypeError):
            return v
    return v


def read_answer_logs(db_path: str, message_ids: list[str]) -> tuple[dict, str | None]:
    """{message_id: normalised log row}, warning. Tolerates missing table/columns."""
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error as e:
        return {}, f"users DB not readable: {e}"
    con.row_factory = sqlite3.Row
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(answer_logs)")]
        if not cols:
            return {}, "users DB has no answer_logs table"
        if "message_id" not in cols:
            return {}, "answer_logs has no message_id column"
        out = {}
        ids = [m for m in message_ids if m]
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            q = f"SELECT * FROM answer_logs WHERE message_id IN ({','.join('?' * len(chunk))})"
            for r in con.execute(q, chunk):
                row = {k: _maybe_json(r[k]) for k in r.keys()}  # noqa: SIM118 (sqlite3.Row)
                out[row["message_id"]] = normalise_log(row)
        return out, None
    except sqlite3.Error as e:
        return {}, f"answer_logs not readable: {e}"
    finally:
        con.close()


def normalise_log(row: dict) -> dict:
    tok_src = row.get("tokens") if isinstance(row.get("tokens"), dict) else {}
    tokens = {}
    for k, names in TOKEN_KEYS.items():
        val = next((tok_src[n] for n in names if n in tok_src), None)
        if val is None:
            val = next((row[n] for n in names if n in row and row[n] is not None), None)
        tokens[k] = val
    tool_calls = row.get("tool_calls")
    if isinstance(tool_calls, str):
        tool_calls = [t for t in tool_calls.split(",") if t]
    total = sum(v for v in tokens.values() if isinstance(v, (int, float))) if any(
        isinstance(v, (int, float)) for v in tokens.values()) else None
    return {"seconds": row.get("seconds"), "model": row.get("model"), "tokens": tokens, "total_tokens": total,
            "cost_usd": row.get("cost_usd"),
            "tool_calls": tool_calls if isinstance(tool_calls, list) else None,
            "tool_rounds": row.get("tool_rounds"), "direct_lookup": row.get("direct_lookup"),
            "attempts": row.get("attempts"), "redacted": row.get("redacted"), "outcome": row.get("outcome"),
            "language": row.get("language"), "request_id": row.get("request_id")}


# ------------------------------------------------------------------ Run A
def run_a_from_file(path: str) -> dict:
    data = json.loads(Path(path).read_text())
    return {q["id"]: q.get("run_a") for q in data.get("questions", []) if q.get("run_a")}


def run_a_local(questions: list[dict]) -> dict:
    sys.path.insert(0, str(ROOT / "src"))
    from gita_search.core import GitaSearch
    s = GitaSearch()
    out = {}
    for q in questions:
        res = s.hybrid_search(q["question"], limit=10)[:10]
        out[q["id"]] = {"top10": [r["verse"]["id"] for r in res], "scores": [r.get("score") for r in res],
                        "rewrite": s.rewrite_default}
    return out


# ------------------------------------------------------------------ one question
def ask_one(api: Api, pool: UserPool, q: dict, language: str, verses: dict) -> dict:
    tries = 0
    while True:
        tries += 1
        user = pool.acquire()
        t_wall = time.time()
        try:
            status, hdrs, events, err, _ = api.ask_stream(user["token"], q["question"], language)
        except (OSError, http.client.HTTPException) as e:
            return {"error": {"code": "client_error", "message": f"{type(e).__name__}: {e}", "http_status": None},
                    "http_status": None, "events": [], "started_at": t_wall}
        if status == 429 and tries < 3 and pool.exhausted(user):
            continue
        break
    rb: dict = {"http_status": status, "user": user["email"], "started_at": t_wall,
                "content_type": hdrs.get("content-type")}
    if status != 200:
        code = (err or {}).get("error", {}).get("code") if isinstance(err, dict) else None
        rb["error"] = {"code": code or f"http_{status}", "message": ((err or {}).get("error") or {}).get("message")
                       if isinstance(err, dict) else None, "http_status": status}
        rb["events"] = []
        return rb
    rb["events"] = [[ev, d, round(t, 3)] for ev, d, t in events]
    plain = [(ev, d) for ev, d, _ in events]
    try:
        check_stream(plain)
        rb["stream_valid"], rb["stream_error"] = True, None
    except (AssertionError, ValueError, KeyError) as e:
        rb["stream_valid"], rb["stream_error"] = False, f"{type(e).__name__}: {e}"

    def first(names):
        return next((round(t, 3) for ev, _, t in events if ev in names), None)
    rb["timing"] = {"first_status_s": first({"status"}), "first_text_s": first({"text", "verse"}),
                    "done_s": first({"done", "error"}), "total_s": round(events[-1][2], 3) if events else None}
    meta = next((d for ev, d, _ in events if ev == "meta"), {})
    rb["conversation_id"], rb["message_id"] = meta.get("conversation_id"), meta.get("message_id")
    rb["meta_language"] = meta.get("language")
    last = events[-1] if events else None
    if last and last[0] == "done":
        d = last[1]
        ans = d.get("answer") or {}
        rb["error"] = None
        rb["blocks"] = ans.get("blocks") or []
        rb["answer_language"] = ans.get("language")
        rb["cited_ids_api"] = ans.get("cited") or []
        rb["done_text"] = d.get("text")
        rb["usage"] = d.get("usage")
        rb["message_id"] = d.get("message_id") or rb["message_id"]
        rb["deltas_match_done"] = deltas_match_done(plain, rb["blocks"])
    elif last and last[0] == "error":
        rb["error"] = {"code": last[1].get("code"), "message": last[1].get("message"), "http_status": 200}
        rb["blocks"] = []
    else:
        rb["error"] = {"code": "stream_incomplete", "message": "stream ended without done or error", "http_status": 200}
        rb["blocks"] = []
    return rb


def finish_run_b(rb: dict, verses: dict, log: dict | None) -> dict:
    blocks = rb.get("blocks") or []
    rb["answer"] = placeholder_answer(blocks, verses) if not rb.get("error") else ""
    rb["answer_rendered"] = rendered_text(blocks)
    rb["placeholders_in_answer"] = re.findall(r"\{\{.*?\}\}", rb["answer"], re.DOTALL)
    rb["cited_ids"] = rb.get("cited_ids_api") or []
    rb["retrieved_ids"] = []  # tool results are not exposed by the API
    t = rb.get("timing") or {}
    client_s = t.get("done_s")
    if log:
        tc = log.get("tool_calls")
        rb["metrics"] = {"seconds": client_s, "server_seconds": log.get("seconds"), "cost_usd": log.get("cost_usd"),
                         "tokens": log.get("tokens"), "total_tokens": log.get("total_tokens"),
                         "tool_calls": len(tc) if isinstance(tc, list) else None, "tool_call_names": tc,
                         "tool_rounds": log.get("tool_rounds"), "attempts": log.get("attempts"),
                         "direct_lookup": log.get("direct_lookup"), "redacted": log.get("redacted"),
                         "model": log.get("model"), "outcome": log.get("outcome"),
                         "forced_final_answer": None, "source": "api+answer_logs"}
        rb["tool_call_count"] = rb["metrics"]["tool_calls"]
    else:
        rb["metrics"] = {"seconds": client_s, "server_seconds": None, "cost_usd": None, "tokens": None,
                         "total_tokens": None, "tool_calls": None, "tool_rounds": None, "attempts": None,
                         "forced_final_answer": None, "source": "api"}
        rb["tool_call_count"] = None
    return rb


# ------------------------------------------------------------------ run
def load_questions(path: str, ids: list[str] | None = None, limit: int | None = None) -> list[dict]:
    qs = json.loads(Path(path).read_text())
    if isinstance(qs, dict):
        qs = qs["questions"]
    if ids:
        want = set(ids)
        qs = [q for q in qs if q["id"] in want or q.get("base_id") in want]
    return qs[:limit] if limit else qs


def run(base_url: str, questions_file: str, *, language: str | None = None, workers: int = 4,
        email: str | None = None, password: str | None = None, signup_if_missing: bool = False,
        users_db: str | None = None, run_a: str = "none", run_a_from: str | None = None,
        ids: list[str] | None = None, limit: int | None = None, timeout: float = 180.0,
        gita_db: Path = DEFAULT_GITA_DB, run_id: str | None = None, log=print) -> dict:
    qs = load_questions(questions_file, ids, limit)
    langs = {language or q.get("language") or "en" for q in qs}
    if len(langs) != 1:
        raise SystemExit(f"one profile language per run, got {sorted(langs)}")
    lang = langs.pop()
    eval_langs = sorted({q.get("eval_language") or lang for q in qs})
    run_date = dt.datetime.now(dt.timezone.utc).date().isoformat()
    run_id = run_id or f"api-{run_date}-{eval_langs[0]}"
    verses = load_verses(gita_db)
    api = Api(base_url, timeout=timeout)
    pool = UserPool(api, lang, email, password, signup_if_missing, tag=f"eval-{eval_langs[0]}")

    if run_a_from:
        ra_map, ra_settings = run_a_from_file(run_a_from), {"computed": True, "source": run_a_from}
    elif run_a == "local":
        ra_map, ra_settings = run_a_local(qs), {"computed": True, "source": "local gita_search hybrid_search"}
    else:
        ra_map, ra_settings = {}, {"computed": False, "note": "Run A is not part of the API; run_a.top10 is empty"}

    started = dt.datetime.now(dt.timezone.utc)
    done_n = [0]
    lock = threading.Lock()

    def work(q):
        rb = ask_one(api, pool, q, lang, verses)
        with lock:
            done_n[0] += 1
            err = (rb.get("error") or {}).get("code")
            log(f"[{done_n[0]}/{len(qs)}] {q['id']}: {err or 'ok'} {((rb.get('timing') or {}).get('done_s'))}s")
        return rb

    with ThreadPoolExecutor(max(1, workers)) as ex:
        rbs = list(ex.map(work, qs))

    logs, log_warning = ({}, None)
    if users_db:
        logs, log_warning = read_answer_logs(users_db, [rb.get("message_id") for rb in rbs])
        if log_warning:
            log(f"warning: {log_warning}")

    out_q = []
    for q, rb in zip(qs, rbs, strict=False):
        finish_run_b(rb, verses, logs.get(rb.get("message_id")))
        base_id = q.get("base_id") or q["id"]
        ra = ra_map.get(base_id) or ra_map.get(q["id"]) or {"top10": []}
        out_q.append({"id": base_id, "type": q["type"], "question": q["question"], "language": lang,
                      "eval_language": q.get("eval_language") or lang, "run_a": ra, "run_b": rb})

    def avg(xs):
        xs = [x for x in xs if isinstance(x, (int, float))]
        return round(sum(xs) / len(xs), 3) if xs else None
    summary = {
        "n": len(out_q),
        "errors": sum(bool(q["run_b"].get("error")) for q in out_q),
        "error_codes": sorted({q["run_b"]["error"]["code"] for q in out_q if q["run_b"].get("error")}),
        "stream_invalid": [q["id"] for q in out_q if q["run_b"].get("stream_valid") is False],
        "deltas_mismatch": [q["id"] for q in out_q if q["run_b"].get("deltas_match_done") is False],
        "avg_first_status_s": avg((q["run_b"].get("timing") or {}).get("first_status_s") for q in out_q),
        "avg_first_text_s": avg((q["run_b"].get("timing") or {}).get("first_text_s") for q in out_q),
        "avg_done_s": avg((q["run_b"].get("timing") or {}).get("done_s") for q in out_q),
        "max_done_s": max([t for q in out_q if (t := (q["run_b"].get("timing") or {}).get("done_s")) is not None],
                          default=None),
        "avg_cost_usd": avg(q["run_b"]["metrics"].get("cost_usd") for q in out_q),
        "total_cost_usd": round(sum(c for q in out_q if isinstance(c := q["run_b"]["metrics"].get("cost_usd"),
                                                                       (int, float))), 4) if logs else None,
    }
    return {
        "run_date": run_date, "run_id": run_id, "source": "api",
        "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "settings": {"base_url": base_url, "questions_file": questions_file, "question_count": len(out_q),
                     "language": lang, "eval_language": eval_langs[0] if len(eval_langs) == 1 else eval_langs,
                     "workers": workers, "users_db": users_db, "answer_logs_warning": log_warning,
                     "run_a": ra_settings, "timeout_s": timeout,
                     "run_b": {"pipeline": "HTTP API POST /v1/ask (SSE), one new conversation per question",
                               "answer": "placeholder form reconstructed from done.answer.blocks (see eval/api_run.py)"}},
        "users": public_users(pool),
        "summary": summary,
        "questions": out_q,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base-url", required=True, help="e.g. http://localhost:8000")
    ap.add_argument("--questions", required=True, help="eval/questions.json or eval/multilingual/questions.<code>.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--language", help="profile language (default: the file's `language` field, else en)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--email", help="log in as this user instead of signing up fresh eval users")
    ap.add_argument("--password")
    ap.add_argument("--signup-if-missing", action="store_true")
    ap.add_argument("--users-db", help="server users DB (read-only) for per-answer tokens/cost/tool calls")
    ap.add_argument("--run-a", choices=["none", "local"], default="none")
    ap.add_argument("--run-a-from", help="copy run_a per question from an earlier results file")
    ap.add_argument("--ids", help="comma-separated question ids to run (default: all)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--timeout", type=float, default=180.0, help="socket timeout per request, seconds")
    ap.add_argument("--gita-db", default=str(DEFAULT_GITA_DB))
    ap.add_argument("--run-id")
    a = ap.parse_args(argv)
    if bool(a.email) != bool(a.password):
        ap.error("--email and --password go together")
    res = run(a.base_url, a.questions, language=a.language, workers=a.workers, email=a.email, password=a.password,
              signup_if_missing=a.signup_if_missing, users_db=a.users_db, run_a=a.run_a, run_a_from=a.run_a_from,
              ids=a.ids.split(",") if a.ids else None, limit=a.limit, timeout=a.timeout, gita_db=Path(a.gita_db),
              run_id=a.run_id)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(res["summary"], indent=2))


if __name__ == "__main__":
    main()
