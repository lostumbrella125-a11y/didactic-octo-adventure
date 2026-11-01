"""Data access for the users DB: users, profiles, usage, conversations, messages, feedback, answer logs."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from .db import Database, ts, ts_seconds

PROFILE_FIELDS = ("name", "age_range", "occupation", "life_stage", "answer_length", "about_me")


class EmailTaken(Exception):
    pass


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def cut(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def next_utc_midnight(now: datetime) -> datetime:
    d = now.astimezone(timezone.utc).date() + timedelta(days=1)
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


def utc_day(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime("%Y-%m-%d")


class Store:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------ users

    def create_user(self, email: str, password_hash: str, language: str, now: datetime) -> str:
        uid = new_id("u")
        stamp = ts(now)
        try:
            with self.db.tx() as c:
                c.execute("INSERT INTO users (id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                          (uid, email, password_hash, stamp))
                c.execute("INSERT INTO profiles (user_id, language, updated_at) VALUES (?, ?, ?)",
                          (uid, language, stamp))
        except sqlite3.IntegrityError as exc:
            raise EmailTaken() from exc
        return uid

    def user_by_email(self, email: str) -> sqlite3.Row | None:
        with self.db.conn() as c:
            row: sqlite3.Row | None = c.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            return row

    def user_by_id(self, uid: str) -> sqlite3.Row | None:
        with self.db.conn() as c:
            row: sqlite3.Row | None = c.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            return row

    def delete_user(self, uid: str) -> None:
        with self.db.tx() as c:
            # Answer logs keep only anonymous metrics.
            c.execute("UPDATE answer_logs SET user_id = NULL, conversation_id = NULL, message_id = NULL, "
                      "request_id = NULL, feedback_comment = NULL WHERE user_id = ?", (uid,))
            c.execute("DELETE FROM users WHERE id = ?", (uid,))

    # ------------------------------------------------------------ profile

    def profile(self, uid: str) -> dict[str, Any]:
        with self.db.conn() as c:
            row = c.execute("SELECT * FROM profiles WHERE user_id = ?", (uid,)).fetchone()
        return {"language": row["language"], **{f: row[f] for f in PROFILE_FIELDS}, "updated_at": row["updated_at"]}

    def update_profile(self, uid: str, changes: dict[str, Any], now: datetime) -> dict[str, Any]:
        cols = [k for k in changes if k == "language" or k in PROFILE_FIELDS]
        with self.db.tx() as c:
            sets = ", ".join(f"{k} = ?" for k in cols)
            params = [changes[k] for k in cols]
            c.execute(f"UPDATE profiles SET {sets + ', ' if sets else ''}updated_at = ? WHERE user_id = ?",
                      (*params, ts(now), uid))
        return self.profile(uid)

    def clear_profile(self, uid: str, now: datetime) -> dict[str, Any]:
        return self.update_profile(uid, {f: None for f in PROFILE_FIELDS}, now)

    # ------------------------------------------------------------ usage / rate limit

    def usage(self, uid: str, now: datetime, limit: int) -> dict[str, Any]:
        with self.db.conn() as c:
            row = c.execute("SELECT count FROM question_usage WHERE user_id = ? AND day = ?",
                            (uid, utc_day(now))).fetchone()
        return {"questions_today": int(row["count"]) if row else 0, "daily_limit": limit,
                "resets_at": ts_seconds(next_utc_midnight(now))}

    def count_question(self, uid: str, now: datetime, limit: int) -> bool:
        """Atomically count one question for today; False (nothing counted) if the limit is reached."""
        day = utc_day(now)
        with self.db.tx() as c:
            row = c.execute("SELECT count FROM question_usage WHERE user_id = ? AND day = ?", (uid, day)).fetchone()
            current = int(row["count"]) if row else 0
            if current >= limit:
                return False
            c.execute("INSERT INTO question_usage (user_id, day, count) VALUES (?, ?, 1) "
                      "ON CONFLICT(user_id, day) DO UPDATE SET count = count + 1", (uid, day))
            c.execute("DELETE FROM question_usage WHERE user_id = ? AND day < ?", (uid, day))
        return True

    # ------------------------------------------------------------ conversations

    def conversation_owner(self, cid: str) -> str | None:
        with self.db.conn() as c:
            row = c.execute("SELECT user_id FROM conversations WHERE id = ?", (cid,)).fetchone()
        return str(row["user_id"]) if row else None

    def _summary(self, c: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        stats = c.execute("SELECT count(*) AS n FROM messages WHERE conversation_id = ?", (row["id"],)).fetchone()
        last = c.execute("SELECT text FROM messages WHERE conversation_id = ? ORDER BY seq DESC LIMIT 1",
                         (row["id"],)).fetchone()
        return {"id": row["id"], "title": row["title"], "created_at": row["created_at"],
                "updated_at": row["updated_at"], "message_count": int(stats["n"]),
                "last_message_preview": cut(last["text"], 140) if last and last["text"].strip() else None}

    def list_conversations(self, uid: str, limit: int, before: str | None) -> tuple[list[dict[str, Any]], str | None]:
        with self.db.conn() as c:
            if before is None:
                rows = c.execute("SELECT * FROM conversations WHERE user_id = ? ORDER BY updated_at DESC, id DESC "
                                 "LIMIT ?", (uid, limit + 1)).fetchall()
            else:
                rows = c.execute("SELECT * FROM conversations WHERE user_id = ? AND updated_at < ? "
                                 "ORDER BY updated_at DESC, id DESC LIMIT ?", (uid, before, limit + 1)).fetchall()
            items = [self._summary(c, r) for r in rows[:limit]]
        next_before = items[-1]["updated_at"] if len(rows) > limit and items else None
        return items, next_before

    def get_conversation(self, uid: str, cid: str) -> dict[str, Any] | None:
        with self.db.conn() as c:
            row = c.execute("SELECT * FROM conversations WHERE id = ? AND user_id = ?", (cid, uid)).fetchone()
            if row is None:
                return None
            out = self._summary(c, row)
            msgs = c.execute("SELECT m.*, f.rating AS f_rating, f.comment AS f_comment FROM messages m "
                             "LEFT JOIN feedback f ON f.message_id = m.id "
                             "WHERE m.conversation_id = ? ORDER BY m.seq", (cid,)).fetchall()
        out["messages"] = [self._message(m) for m in msgs]
        return out

    @staticmethod
    def _message(m: sqlite3.Row) -> dict[str, Any]:
        return {"id": m["id"], "role": m["role"], "created_at": m["created_at"], "text": m["text"],
                "language": m["language"],
                "answer": json.loads(m["answer_json"]) if m["answer_json"] else None,
                "feedback": {"rating": m["f_rating"], "comment": m["f_comment"]} if m["f_rating"] else None,
                "error": m["error"]}

    def delete_conversation(self, uid: str, cid: str) -> bool:
        with self.db.tx() as c:
            cur = c.execute("DELETE FROM conversations WHERE id = ? AND user_id = ?", (cid, uid))
            return cur.rowcount > 0

    def start_turn(self, uid: str, cid: str | None, question: str, language: str,
                   now: datetime) -> tuple[str, str]:
        """Create the conversation (if cid is None) and store the user message. -> (conversation_id, message_id)."""
        stamp = ts(now)
        mid = new_id("m")
        with self.db.tx() as c:
            if cid is None:
                cid = new_id("c")
                c.execute("INSERT INTO conversations (id, user_id, title, created_at, updated_at) "
                          "VALUES (?, ?, ?, ?, ?)", (cid, uid, cut(question, 80), stamp, stamp))
            else:
                c.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (stamp, cid))
            c.execute("INSERT INTO messages (id, conversation_id, user_id, role, created_at, text, language) "
                      "VALUES (?, ?, ?, 'user', ?, ?, ?)", (mid, cid, uid, stamp, question, language))
        return cid, mid

    def history(self, cid: str, turns: int) -> list[tuple[str, str]]:
        """Last `turns` successful (question, answer_placeholder) pairs, oldest first."""
        if turns <= 0:
            return []
        with self.db.conn() as c:
            rows = c.execute(
                "SELECT u.text AS question, a.answer_placeholder AS placeholder FROM messages a "
                "JOIN messages u ON u.id = a.reply_to "
                "WHERE a.conversation_id = ? AND a.role = 'assistant' AND a.error IS NULL "
                "AND a.answer_placeholder IS NOT NULL ORDER BY a.seq DESC LIMIT ?", (cid, turns)).fetchall()
        return [(r["question"], r["placeholder"]) for r in reversed(rows)]

    def store_answer(self, *, uid: str, cid: str, mid: str, reply_to: str, language: str, now: datetime,
                     text: str, answer: dict[str, Any] | None, placeholder: str | None, error: str | None,
                     log: dict[str, Any]) -> None:
        """Store the assistant message and the answer log row in one transaction. If the user or conversation
        was deleted meanwhile, only the (anonymous) log row is kept."""
        stamp = ts(now)
        with self.db.tx() as c:
            alive = c.execute("SELECT 1 FROM conversations WHERE id = ? AND user_id = ?", (cid, uid)).fetchone()
            if alive:
                c.execute("INSERT INTO messages (id, conversation_id, user_id, role, reply_to, created_at, text, "
                          "language, answer_json, answer_placeholder, error) "
                          "VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?)",
                          (mid, cid, uid, reply_to, stamp, text, language,
                           json.dumps(answer, ensure_ascii=False) if answer is not None else None,
                           placeholder, error))
                c.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (stamp, cid))
            else:
                log = {**log, "user_id": None, "conversation_id": None, "message_id": None, "request_id": None}
            tokens = log.get("tokens") or {}
            c.execute(
                "INSERT INTO answer_logs (request_id, user_id, conversation_id, message_id, language, started_at, "
                "seconds, model, tokens_input, tokens_output, tokens_cache_read, tokens_cache_creation, cost_usd, "
                "tool_calls, tool_rounds, direct_lookup, attempts, redacted, cited, outcome) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (log.get("request_id"), log.get("user_id"), log.get("conversation_id"), log.get("message_id"),
                 log.get("language"), log["started_at"], log.get("seconds"), log.get("model"),
                 tokens.get("input"), tokens.get("output"), tokens.get("cache_read"), tokens.get("cache_creation"),
                 log.get("cost_usd"), json.dumps(log.get("tool_calls") or []), log.get("tool_rounds"),
                 _int_or_none(log.get("direct_lookup")), log.get("attempts"), _int_or_none(log.get("redacted")),
                 json.dumps(log.get("cited") or []), log["outcome"]))

    # ------------------------------------------------------------ feedback

    def assistant_message_owner(self, mid: str) -> str | None:
        with self.db.conn() as c:
            row = c.execute("SELECT user_id FROM messages WHERE id = ? AND role = 'assistant'", (mid,)).fetchone()
        return str(row["user_id"]) if row else None

    def set_feedback(self, uid: str, mid: str, rating: str, comment: str | None, now: datetime) -> None:
        stamp = ts(now)
        with self.db.tx() as c:
            c.execute("INSERT INTO feedback (message_id, user_id, rating, comment, created_at, updated_at) "
                      "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(message_id) DO UPDATE SET rating = excluded.rating, "
                      "comment = excluded.comment, updated_at = excluded.updated_at",
                      (mid, uid, rating, comment, stamp, stamp))
            c.execute("UPDATE answer_logs SET feedback_rating = ?, feedback_comment = ? WHERE message_id = ?",
                      (rating, comment, mid))


def _int_or_none(v: Any) -> int | None:
    if v is None:
        return None
    return 1 if bool(v) else 0
