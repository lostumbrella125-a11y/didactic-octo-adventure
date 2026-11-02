"""POST /v1/ask: run the pipeline in a worker thread and turn its events into the SSE stream (CONTRACT 5).

The turn runs in its own asyncio task (`AskTurn.run`), separate from the HTTP response: if the client
disconnects, the response generator is cancelled but the turn still finishes and stores the answer.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pipeline.interface import (
    LANGUAGES,
    AnswerPipeline,
    AnswerRequest,
    Done,
    PipelineError,
    Status,
    TextDelta,
    VerseCardEvent,
)

from .db import ts_seconds
from .store import Store

answers_log = logging.getLogger("gita.answers")
log = logging.getLogger("gita.server")

STAGES = {"understanding", "searching", "reading", "writing", "checking"}
SECTIONS = {"summary", "verses", "interpretation", "other"}
SSE_ERROR_MESSAGES = {
    "pipeline_failed": "Sorry, something went wrong while answering. Please try again.",
    "service_unavailable": "The answering service is unavailable right now. Please try again later.",
    "timeout": "Sorry, the answer took too long. Please try again.",
}
METRIC_KEYS = ("model", "cost_usd", "tool_calls", "tool_rounds", "direct_lookup", "attempts", "redacted")


@dataclass
class _Failure:
    code: str
    internal: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)
    exc_info: tuple[Any, Any, Any] | None = None


def sse_frame(event_id: int, event: str, data: dict[str, Any]) -> str:
    return f"id: {event_id}\nevent: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


PING = ": ping\n\n"


class AskTurn:
    def __init__(self, *, store: Store, pipeline: AnswerPipeline, request: AnswerRequest, user_id: str,
                 conversation_id: str, user_message_id: str, message_id: str, language: str,
                 timeout_s: float, ping_s: float, clock: Callable[[], datetime], daily_limit: int) -> None:
        self.store = store
        self.pipeline = pipeline
        self.request = request
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.user_message_id = user_message_id
        self.message_id = message_id
        self.language = language
        self.timeout_s = timeout_s
        self.ping_s = ping_s
        self.clock = clock
        self.daily_limit = daily_limit
        self.out: asyncio.Queue[str | None] = asyncio.Queue()
        self._next_id = 0
        self._terminal_sent = False
        self.started_at = clock()
        self._t0 = time.monotonic()

    # ------------------------------------------------------------ output

    def _emit(self, event: str, data: dict[str, Any]) -> None:
        if event in ("done", "error"):
            self._terminal_sent = True
        self._next_id += 1
        self.out.put_nowait(sse_frame(self._next_id, event, data))

    async def frames(self) -> AsyncIterator[str]:
        """The HTTP response body. Cancelling it (client gone) does not stop the turn."""
        while True:
            item = await self.out.get()
            if item is None:
                return
            yield item

    # ------------------------------------------------------------ turn

    async def run(self) -> None:
        try:
            self._emit("meta", {"conversation_id": self.conversation_id, "user_message_id": self.user_message_id,
                                "message_id": self.message_id, "language": self.language})
            self._emit("status", {"stage": "understanding", "detail": None})
            try:
                result: Done | _Failure = await self._consume()
            except Exception as exc:  # noqa: BLE001 - a bug here; still answer and store something
                result = _Failure("pipeline_failed", internal="ask turn failed",
                                  exc_info=(type(exc), exc, exc.__traceback__))
            if isinstance(result, Done):
                result = self._check_done(result)
            await self._finish(result)
        except Exception:
            log.exception("ask turn failed", extra={"request_id": self.request.request_id})
        finally:
            if not self._terminal_sent:  # the stream always ends with done or error
                self._emit("error", {"code": "pipeline_failed", "message": SSE_ERROR_MESSAGES["pipeline_failed"]})
            self.out.put_nowait(None)

    async def _consume(self) -> Done | _Failure:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
        cancel = threading.Event()

        def put(item: tuple[str, Any]) -> None:
            try:
                loop.call_soon_threadsafe(q.put_nowait, item)
            except RuntimeError:  # loop closed (server shutting down)
                pass

        def worker() -> None:
            gen = None
            try:
                gen = self.pipeline.stream(self.request)
                for ev in gen:
                    if cancel.is_set():
                        break
                    put(("event", ev))
                    if isinstance(ev, (Done, PipelineError)):
                        break
            except BaseException as exc:  # noqa: BLE001 - a raise from stream() is a pipeline bug
                put(("raise", exc))
            finally:
                close = getattr(gen, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        log.debug("pipeline generator close() failed", exc_info=True)
                put(("end", None))

        threading.Thread(target=worker, name=f"pipeline-{self.message_id}", daemon=True).start()
        deadline = loop.time() + self.timeout_s
        answer_started = False
        last_status: tuple[str, str | None] = ("understanding", None)  # sent before the pipeline started
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                cancel.set()
                return _Failure("timeout", internal=f"no answer within {self.timeout_s}s")
            try:
                kind, payload = await asyncio.wait_for(q.get(), timeout=min(remaining, self.ping_s))
            except TimeoutError:
                if loop.time() < deadline:
                    self.out.put_nowait(PING)
                continue
            if kind == "raise":
                return _Failure("pipeline_failed", internal="pipeline.stream() raised",
                                exc_info=(type(payload), payload, payload.__traceback__))
            if kind == "end":
                return _Failure("pipeline_failed", internal="pipeline ended without Done or PipelineError")
            ev = payload
            if isinstance(ev, Status):
                detail = ev.detail if isinstance(ev.detail, str) else None
                if not answer_started and ev.stage in STAGES and (ev.stage, detail) != last_status:
                    last_status = (ev.stage, detail)
                    self._emit("status", {"stage": ev.stage, "detail": detail})
            elif isinstance(ev, TextDelta):
                if isinstance(ev.text, str) and ev.text:
                    answer_started = True
                    section = ev.section if ev.section in SECTIONS else "other"
                    self._emit("text", {"section": section, "delta": ev.text})
            elif isinstance(ev, VerseCardEvent):
                answer_started = True
                self._emit("verse", {"card": ev.card})
            elif isinstance(ev, Done):
                return ev
            elif isinstance(ev, PipelineError):
                code = ev.code if ev.code in SSE_ERROR_MESSAGES else "pipeline_failed"
                return _Failure(code, internal=f"PipelineError: {ev.internal}",
                                metrics=ev.metrics if isinstance(ev.metrics, dict) else {})
            else:
                return _Failure("pipeline_failed", internal=f"unknown pipeline event {type(ev).__name__}")

    def _check_done(self, done: Done) -> Done | _Failure:
        ok = (isinstance(done.blocks, list) and len(done.blocks) > 0
              and all(isinstance(b, dict) for b in done.blocks)
              and isinstance(done.answer_placeholder, str) and isinstance(done.text, str)
              and isinstance(done.cited, (list, tuple)) and all(isinstance(c, str) for c in done.cited))
        if not ok:
            return _Failure("pipeline_failed", internal="Done event is malformed",
                            metrics=done.metrics if isinstance(done.metrics, dict) else {})
        return done

    async def _finish(self, result: Done | _Failure) -> None:
        now = self.clock()
        metrics = result.metrics if isinstance(result.metrics, dict) else {}
        if isinstance(result, Done):
            language = result.language if result.language in LANGUAGES else self.language
            answer: dict[str, Any] | None = {"blocks": result.blocks, "cited": list(result.cited),
                                             "language": language}
            text, placeholder, error, outcome = result.text, result.answer_placeholder, None, "ok"
            cited = list(result.cited)
        else:
            language = self.language
            answer, placeholder, error, outcome = None, None, result.code, result.code
            text = SSE_ERROR_MESSAGES[result.code]
            cited = []
        record = self._log_record(metrics, language, cited, outcome)
        if isinstance(result, _Failure):
            log.error("answer failed: %s", result.internal, exc_info=result.exc_info,
                      extra={"request_id": self.request.request_id,
                             "fields": {"code": result.code, "message_id": self.message_id}})
        try:
            await asyncio.to_thread(
                self.store.store_answer, uid=self.user_id, cid=self.conversation_id, mid=self.message_id,
                reply_to=self.user_message_id, language=language, now=now, text=text, answer=answer,
                placeholder=placeholder, error=error, log=record)
        except Exception:
            log.exception("failed to store answer", extra={"request_id": self.request.request_id})
            if answer is not None:
                answer, outcome = None, "pipeline_failed"
                record["outcome"] = outcome
        answers_log.info("answer", extra={"request_id": self.request.request_id, "fields": record})
        if answer is not None:
            usage = await asyncio.to_thread(self.store.usage, self.user_id, now, self.daily_limit)
            self._emit("done", {"message_id": self.message_id, "answer": answer, "text": text, "usage": usage})
        else:
            code = outcome if outcome in SSE_ERROR_MESSAGES else "pipeline_failed"
            self._emit("error", {"code": code, "message": SSE_ERROR_MESSAGES[code]})

    def _log_record(self, metrics: dict[str, Any], language: str, cited: list[str], outcome: str) -> dict[str, Any]:
        tokens = metrics.get("tokens") if isinstance(metrics.get("tokens"), dict) else {}
        assert isinstance(tokens, dict)
        rec: dict[str, Any] = {
            "request_id": self.request.request_id, "user_id": self.user_id,
            "conversation_id": self.conversation_id, "message_id": self.message_id,
            "language": language, "started_at": ts_seconds(self.started_at),
            "seconds": round(time.monotonic() - self._t0, 3),
            "tokens": {k: tokens.get(k) for k in ("input", "output", "cache_read", "cache_creation")},
            "cited": cited, "outcome": outcome,
        }
        for k in METRIC_KEYS:
            rec[k] = metrics.get(k)
        if not isinstance(rec["tool_calls"], list):
            rec["tool_calls"] = []
        return rec
