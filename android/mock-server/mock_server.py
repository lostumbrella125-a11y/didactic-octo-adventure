#!/usr/bin/env python3
"""In-memory mock of the Gita chatbot API (docs/CONTRACT.md, contract 1.0). Python stdlib only.

    python3 android/mock-server/mock_server.py --port 8000 [--rate-limit 30] [--sse-error CODE]
            [--delay 0.05] [--host 0.0.0.0]

--port 0 picks a free port. The first line on stdout is always `MOCK_SERVER_PORT=<port>`.

Test hooks (mock only, not part of the contract):
- `--rate-limit N`: questions per user per UTC day (default 30) -> 429 rate_limited.
- `--sse-error CODE`: every ask ends with an SSE `error` event (pipeline_failed |
  service_unavailable | timeout) after meta and status.
- A question starting with `!error:<code>` ends that one stream with that SSE error.
- A question starting with `!http500` answers 500 server_error, `!http503` 503 service_unavailable.
- `--delay S`: seconds between SSE events (default 0.05) so streaming is visible in the app.

Verse cards come from fixtures.json (verbatim from data/gita.sqlite; see gen_fixtures.py).
"""
import argparse
import base64
import hashlib
import hmac
import json
import re
import secrets
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
FIX = json.loads((HERE / "fixtures.json").read_text(encoding="utf-8"))
LANG_CODES = [lang["code"] for lang in FIX["languages"]]
SECRET = secrets.token_bytes(32)
AGE = ["under_18", "18_24", "25_34", "35_44", "45_54", "55_64", "65_plus"]
LIFE = ["student", "working", "homemaker", "parent", "retired", "other"]
LENGTH = ["short", "medium", "detailed"]
SSE_ERRORS = {
    "pipeline_failed": "Sorry, something went wrong while answering. Please try again.",
    "service_unavailable": "The answer service is unavailable right now. Please try again later.",
    "timeout": "The answer took too long. Please try again.",
}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_BODY = 64 * 1024


def now():
    return datetime.now(timezone.utc)


def ts(dt=None):
    return (dt or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def make_jwt(sub):
    iat = int(time.time())
    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps({"sub": sub, "iat": iat, "exp": iat + 30 * 86400}).encode())
    sig = b64(hmac.new(SECRET, f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def check_jwt(tok):
    try:
        head, body, sig = tok.split(".")
        want = b64(hmac.new(SECRET, f"{head}.{body}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(want, sig):
            return None
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return claims["sub"] if claims["exp"] > time.time() else None
    except Exception:
        return None


def strip_md(md):
    out = re.sub(r"\*\*|\*|^#+\s*", "", md, flags=re.M)
    out = re.sub(r"^\s*[-•]\s+", "", out, flags=re.M)
    return re.sub(r"\s+", " ", out).strip()


class ApiError(Exception):
    def __init__(self, status, code, message, details=None, headers=None):
        super().__init__(message)
        self.status, self.code, self.message, self.details, self.headers = status, code, message, details, headers or {}


class Store:
    def __init__(self, rate_limit):
        self.lock = threading.Lock()
        self.rate_limit = rate_limit
        self.users = {}       # id -> user dict (with pw hash)
        self.by_email = {}    # email -> id
        self.convs = {}       # id -> conversation dict (with owner, messages)
        self.usage = {}       # user id -> (date, count)

    def usage_of(self, uid):
        day, count = self.usage.get(uid, (None, 0))
        today = now().date()
        if day != today:
            count = 0
        resets = datetime(today.year, today.month, today.day, tzinfo=timezone.utc) + timedelta(days=1)
        return {"questions_today": count, "daily_limit": self.rate_limit, "resets_at": ts(resets)}

    def count_question(self, uid):
        u = self.usage_of(uid)
        self.usage[uid] = (now().date(), u["questions_today"] + 1)

    def public_user(self, uid):
        u = self.users[uid]
        return {"id": uid, "email": u["email"], "created_at": u["created_at"], "profile": dict(u["profile"]),
                "usage": self.usage_of(uid)}


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt, hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 1000)


def summary(c):
    return {k: c[k] for k in ("id", "title", "created_at", "updated_at", "message_count", "last_message_preview")}


def build_answer(lang, verse_ids):
    """-> list of SSE (event, data) for the answer part, and the final Answer blocks."""
    p = FIX["prose"][lang]
    events, blocks = [], []

    def text(section, s):
        # Emit as phrase-sized deltas; the concatenation equals the block markdown (contract 5).
        parts = re.findall(r".{1,40}(?:\s+|$)|.+", s, flags=re.S)
        for part in parts:
            if part:
                events.append(("text", {"section": section, "delta": part}))
        if blocks and blocks[-1]["type"] == "text" and blocks[-1]["section"] == section:
            blocks[-1]["markdown"] += s
        else:
            blocks.append({"type": "text", "section": section, "markdown": s})

    text("summary", p["summary"])
    text("verses", p["verses"])
    for vid in verse_ids:
        v = FIX["verses"][vid]
        card = {k: v[k] for k in ("id", "chapter", "verse", "speaker", "addressee", "sanskrit", "iast")}
        card["user_script"] = v["user_script"].get(lang)
        card.update({"translation": v["translation"], "translator": v["translator"],
                     "meaning": p["meaning"][vid], "meaning_language": lang})
        events.append(("verse", {"card": card}))
        blocks.append({"type": "verse", "card": card})
    text("interpretation", p["interp_heading"] + p["interp"])
    plain = " ".join([strip_md(p["summary"])] + [f"{vid}: {p['meaning'][vid]}" for vid in verse_ids]
                     + [strip_md(p["interp_heading"]), strip_md(p["interp"])])
    return events, {"blocks": blocks, "cited": list(verse_ids), "language": lang}, plain


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "GitaMock/1.0"
    store: Store = None
    sse_error = None
    delay = 0.05

    def log_message(self, fmt, *args):  # quiet
        if self.server.verbose:
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    # ---- plumbing -------------------------------------------------------------------------
    def send_json(self, status, obj, headers=None):
        body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("X-Request-Id", self.request_id)
        if obj is not None:
            self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ApiError(413, "invalid_request", "Request body too large.")
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except ValueError:
            raise ApiError(400, "invalid_request", "Body is not valid JSON.") from None
        if not isinstance(data, dict):
            raise ApiError(400, "invalid_request", "Body must be a JSON object.")
        return data

    def auth(self):
        h = self.headers.get("Authorization", "")
        uid = check_jwt(h[7:]) if h.startswith("Bearer ") else None
        if not uid or uid not in self.store.users:
            raise ApiError(401, "unauthorized", "Please log in again.")
        return uid

    def dispatch(self, method):
        self.request_id = uuid.uuid4().hex[:16]
        path = urlparse(self.path)
        routes = [
            ("GET", r"/health", self.health, False),
            ("GET", r"/v1/languages", self.languages, False),
            ("POST", r"/v1/auth/signup", self.signup, False),
            ("POST", r"/v1/auth/login", self.login, False),
            ("GET", r"/v1/me", self.me, True),
            ("DELETE", r"/v1/me", self.delete_me, True),
            ("GET", r"/v1/profile", self.get_profile, True),
            ("PUT", r"/v1/profile", self.put_profile, True),
            ("DELETE", r"/v1/profile", self.delete_profile, True),
            ("GET", r"/v1/conversations", self.list_convs, True),
            ("GET", r"/v1/conversations/([^/]+)", self.get_conv, True),
            ("DELETE", r"/v1/conversations/([^/]+)", self.delete_conv, True),
            ("POST", r"/v1/ask", self.ask, True),
            ("POST", r"/v1/messages/([^/]+)/feedback", self.feedback, True),
        ]
        try:
            for m, pattern, fn, needs_auth in routes:
                match = re.fullmatch(pattern, path.path)
                if match and m == method:
                    uid = self.auth() if needs_auth else None
                    args = ([uid] if needs_auth else []) + list(match.groups())
                    return fn(*args, query=parse_qs(path.query))
            if any(re.fullmatch(p, path.path) for _, p, _, _ in routes):
                raise ApiError(400, "invalid_request", "Method not allowed.")
            raise ApiError(404, "not_found", "Not found.")
        except ApiError as e:
            self.send_json(e.status, {"error": {"code": e.code, "message": e.message, "details": e.details}}, e.headers)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:  # never leak internals
            import traceback
            traceback.print_exc()
            self.send_json(500, {"error": {"code": "server_error", "message": "Something went wrong.", "details": None}})

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def do_PUT(self):
        self.dispatch("PUT")

    def do_DELETE(self):
        self.dispatch("DELETE")

    # ---- endpoints ------------------------------------------------------------------------
    def health(self, query):
        self.send_json(200, {"status": "ok", "version": "1.0.0-mock",
                             "checks": {"users_db": "ok", "verses_db": "ok", "verses": 700}})

    def languages(self, query):
        self.send_json(200, {"languages": FIX["languages"]})

    def signup(self, query):
        b = self.body()
        email, pw, lang = b.get("email"), b.get("password"), b.get("language", "en")
        fields = {}
        if not isinstance(email, str) or not EMAIL_RE.match(email.strip()) or len(email) > 254:
            fields["email"] = "must be a valid email address"
        if not isinstance(pw, str) or not 8 <= len(pw) <= 128:
            fields["password"] = "must be 8-128 characters"
        if lang not in LANG_CODES:
            fields["language"] = "unsupported language"
        if fields:
            raise ApiError(400, "invalid_request", "Some fields are invalid.", {"fields": fields})
        email = email.strip().lower()
        with self.store.lock:
            if email in self.store.by_email:
                raise ApiError(409, "email_taken", "An account with this email already exists.")
            uid = "u_" + uuid.uuid4().hex[:12]
            salt, h = hash_pw(pw)
            self.store.users[uid] = {
                "email": email, "salt": salt, "pw": h, "created_at": ts(),
                "profile": {"language": lang, "name": None, "age_range": None, "occupation": None,
                            "life_stage": None, "answer_length": None, "about_me": None, "updated_at": ts()},
            }
            self.store.by_email[email] = uid
            self.send_json(201, {"token": make_jwt(uid), "user": self.store.public_user(uid)})

    def login(self, query):
        b = self.body()
        email, pw = b.get("email"), b.get("password")
        if not isinstance(email, str) or not isinstance(pw, str):
            raise ApiError(400, "invalid_request", "Email and password are required.",
                           {"fields": {k: "required" for k in ("email", "password") if not isinstance(b.get(k), str)}})
        uid = self.store.by_email.get(email.strip().lower())
        u = self.store.users.get(uid) if uid else None
        salt = u["salt"] if u else b"0" * 16
        _, h = hash_pw(pw, salt)
        if not u or not hmac.compare_digest(h, u["pw"]):
            raise ApiError(401, "invalid_credentials", "Wrong email or password.")
        self.send_json(200, {"token": make_jwt(uid), "user": self.store.public_user(uid)})

    def me(self, uid, query):
        self.send_json(200, self.store.public_user(uid))

    def delete_me(self, uid, query):
        with self.store.lock:
            u = self.store.users.pop(uid)
            self.store.by_email.pop(u["email"], None)
            for cid in [c for c, v in self.store.convs.items() if v["owner"] == uid]:
                del self.store.convs[cid]
        self.send_json(204, None)

    def get_profile(self, uid, query):
        self.send_json(200, self.store.users[uid]["profile"])

    def put_profile(self, uid, query):
        b = self.body()
        prof = dict(self.store.users[uid]["profile"])
        fields = {}
        rules = {"name": 60, "occupation": 80, "about_me": 500}
        enums = {"age_range": AGE, "life_stage": LIFE, "answer_length": LENGTH}
        for k, v in b.items():
            if k == "language":
                if v not in LANG_CODES:
                    fields[k] = "unsupported language"
                else:
                    prof[k] = v
            elif k in rules:
                if v is not None and not isinstance(v, str):
                    fields[k] = "must be a string or null"
                    continue
                v = (v or "").strip() or None
                if v is not None and len(v) > rules[k]:
                    fields[k] = f"at most {rules[k]} characters"
                else:
                    prof[k] = v
            elif k in enums:
                if v is not None and v not in enums[k]:
                    fields[k] = "invalid value"
                else:
                    prof[k] = v
        if fields:
            raise ApiError(400, "invalid_request", "Some fields are invalid.", {"fields": fields})
        prof["updated_at"] = ts()
        self.store.users[uid]["profile"] = prof
        self.send_json(200, prof)

    def delete_profile(self, uid, query):
        prof = self.store.users[uid]["profile"]
        for k in ("name", "age_range", "occupation", "life_stage", "answer_length", "about_me"):
            prof[k] = None
        prof["updated_at"] = ts()
        self.send_json(200, prof)

    def own_conv(self, uid, cid):
        c = self.store.convs.get(cid)
        if not c or c["owner"] != uid:
            raise ApiError(404, "not_found", "Conversation not found.")
        return c

    def list_convs(self, uid, query):
        try:
            limit = max(1, min(100, int(query.get("limit", ["50"])[0])))
        except ValueError:
            raise ApiError(400, "invalid_request", "limit must be an integer.", {"fields": {"limit": "integer"}}) from None
        before = query.get("before", [None])[0]
        items = sorted((c for c in self.store.convs.values() if c["owner"] == uid),
                       key=lambda c: (c["updated_at"], c["seq"]), reverse=True)
        if before:
            items = [c for c in items if c["updated_at"] < before]
        page = items[:limit]
        nxt = page[-1]["updated_at"] if len(items) > limit else None
        self.send_json(200, {"conversations": [summary(c) for c in page], "next_before": nxt})

    def get_conv(self, uid, cid, query):
        c = self.own_conv(uid, cid)
        self.send_json(200, dict(summary(c), messages=c["messages"]))

    def delete_conv(self, uid, cid, query):
        self.own_conv(uid, cid)
        del self.store.convs[cid]
        self.send_json(204, None)

    def feedback(self, uid, mid, query):
        b = self.body()
        rating, comment = b.get("rating"), b.get("comment")
        if rating not in ("up", "down") or (comment is not None and (not isinstance(comment, str) or len(comment) > 1000)):
            raise ApiError(400, "invalid_request", "Invalid feedback.", {"fields": {"rating": "up or down"}})
        comment = (comment or "").strip() or None
        for c in self.store.convs.values():
            if c["owner"] != uid:
                continue
            for m in c["messages"]:
                if m["id"] == mid and m["role"] == "assistant":
                    m["feedback"] = {"rating": rating, "comment": comment}
                    return self.send_json(200, {"message_id": mid, "rating": rating, "comment": comment})
        raise ApiError(404, "not_found", "Message not found.")

    def ask(self, uid, query):
        b = self.body()
        q = b.get("question")
        cid = b.get("conversation_id")
        if not isinstance(q, str) or not 1 <= len(q.strip()) <= 1000:
            raise ApiError(400, "invalid_request", "The question must be 1-1000 characters.",
                           {"fields": {"question": "1-1000 characters"}})
        if cid is not None and not isinstance(cid, str):
            raise ApiError(400, "invalid_request", "Invalid conversation id.", {"fields": {"conversation_id": "string or null"}})
        q = q.strip()
        st = self.store
        with st.lock:
            conv = self.own_conv(uid, cid) if cid else None
            usage = st.usage_of(uid)
            if usage["questions_today"] >= st.rate_limit:
                secs = max(1, int((datetime.strptime(usage["resets_at"], "%Y-%m-%dT%H:%M:%SZ")
                                   .replace(tzinfo=timezone.utc) - now()).total_seconds()))
                raise ApiError(429, "rate_limited", "Daily question limit reached.",
                               {"limit": st.rate_limit, "resets_at": usage["resets_at"]}, {"Retry-After": str(secs)})
            st.count_question(uid)
            if q.startswith("!http500"):
                raise ApiError(500, "server_error", "Something went wrong.")
            if q.startswith("!http503"):
                raise ApiError(503, "service_unavailable", "The answer service is unavailable right now.")
            lang = st.users[uid]["profile"]["language"]
            t = ts()
            if conv is None:
                conv = {"id": "c_" + uuid.uuid4().hex[:12], "owner": uid, "title": q[:80], "created_at": t,
                        "updated_at": t, "message_count": 0, "last_message_preview": None, "messages": [],
                        "seq": len(st.convs) + time.time()}
                st.convs[conv["id"]] = conv
            umsg = {"id": "m_" + uuid.uuid4().hex[:12], "role": "user", "created_at": t, "text": q,
                    "language": lang, "answer": None, "feedback": None, "error": None}
            conv["messages"].append(umsg)
            conv["message_count"] += 1
            conv["updated_at"] = t
            conv["seq"] = time.time()
            amid = "m_" + uuid.uuid4().hex[:12]

        err = self.sse_error
        m = re.match(r"!error:(\w+)", q)
        if m and m.group(1) in SSE_ERRORS:
            err = m.group(1)
        first = len(conv["messages"]) <= 1
        verse_ids = ["2.47", "2.63"] if first else ["2.63"]

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("X-Request-Id", self.request_id)
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        n = [0]

        def send(event, data):
            n[0] += 1
            self.wfile.write(f"id: {n[0]}\nevent: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
            self.wfile.flush()
            if self.delay:
                time.sleep(self.delay)

        send("meta", {"conversation_id": conv["id"], "user_message_id": umsg["id"], "message_id": amid, "language": lang})
        self.wfile.write(b": ping\n\n")
        for stage, detail in (("understanding", None), ("searching", None), ("reading", verse_ids[0]),
                              ("writing", None), ("checking", None)):
            send("status", {"stage": stage, "detail": detail})
        with st.lock:
            amsg = {"id": amid, "role": "assistant", "created_at": ts(), "language": lang, "feedback": None}
            if err:
                amsg.update(text=SSE_ERRORS[err], answer=None, error=err)
            else:
                events, answer, plain = build_answer(lang, verse_ids)
                amsg.update(text=plain, answer=answer, error=None)
            conv["messages"].append(amsg)
            conv["message_count"] += 1
            conv["updated_at"] = amsg["created_at"]
            conv["last_message_preview"] = amsg["text"][:140]
        if err:
            send("error", {"code": err, "message": SSE_ERRORS[err]})
            return
        for ev, data in events:
            send(ev, data)
        send("done", {"message_id": amid, "answer": answer, "text": plain, "usage": st.usage_of(uid)})


def make_server(host="127.0.0.1", port=0, rate_limit=30, sse_error=None, delay=0.05, verbose=False):
    handler = type("H", (Handler,), {"store": Store(rate_limit), "sse_error": sse_error, "delay": delay})
    srv = ThreadingHTTPServer((host, port), handler)
    srv.daemon_threads = True
    srv.verbose = verbose
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--rate-limit", type=int, default=30)
    ap.add_argument("--sse-error", choices=sorted(SSE_ERRORS), default=None)
    ap.add_argument("--delay", type=float, default=0.05)
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    srv = make_server(a.host, a.port, a.rate_limit, a.sse_error, a.delay, a.verbose)
    print(f"MOCK_SERVER_PORT={srv.server_address[1]}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
