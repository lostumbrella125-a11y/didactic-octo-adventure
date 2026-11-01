"""Backend `api`: the agent loop on the Claude API (Anthropic SDK), tools run in-process.

Per request:
- tools (6, last one with cache_control) -> system[0] CORE_PROMPT (cache_control) -> system[1]
  request block (language, headings, <user_profile>; not cached) -> messages (history + question).
  The cached prefix (tools + core prompt) is the same for every user and language. A top-level
  automatic cache breakpoint also caches the growing conversation inside the tool loop.
- Up to MAX_TOOL_ROUNDS rounds of tool calls (parallel calls in one response = one round). After
  the last round the tool results go back with FINAL_ANSWER_PROMPT and tool_choice "none", so the
  model must answer from what it has read.
- A retry (validator rejection) continues the same conversation; a direct lookup is one request
  without tools.
- Adaptive thinking is always on for Opus 5.5; depth is set with output_config.effort. Refusals
  fall back server-side (fallbacks="default"); a refusal that still stands is an error.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any, Callable

from gita_search import GitaSearch

from .backend import Cancelled, RequestContext
from .errors import AgentFailure
from .interface import Status
from .prompts import CORE_PROMPT, FINAL_ANSWER_PROMPT, MAX_TOOL_ROUNDS, RETRY_PROMPT, history_messages
from .tools import ToolExecutor, cached_tools, status_for

log = logging.getLogger("gita.pipeline.api")

FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _attr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def supports_fallbacks(model: str) -> bool:
    """Server-side refusal fallbacks are not available on Haiku models."""
    return not model.startswith("claude-haiku")


class ApiBackend:
    name = "api"

    def __init__(self, model: str, search: GitaSearch, client: Any = None,
                 client_factory: Callable[[], Any] | None = None, effort: str = "medium",
                 direct_effort: str = "low", max_tokens: int = 16000, rewrite: bool | None = None,
                 fallbacks: bool = True, rewriter: Any = None, rewrite_model: str | None = None,
                 direct_model: str | None = None):
        self.model = model
        self.rewrite_model = rewrite_model or model  # query rewriting
        self.direct_model = direct_model or model  # direct-lookup call and its retry
        self.search = search
        self._client = client
        self._client_factory = client_factory
        self._lock = threading.Lock()
        self.effort = effort
        self.direct_effort = direct_effort
        self.max_tokens = max_tokens
        self.fallbacks = fallbacks
        self.rewrite = search.rewrite_default if rewrite is None else rewrite
        self._rewriter: Any = rewriter

    def ready(self) -> bool:
        """Cheap configuration check (no network): a client was injected or credentials are set."""
        if self._client is not None or self._client_factory is not None:
            return True
        return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))

    @property
    def client(self) -> Any:
        with self._lock:
            if self._client is None:
                if self._client_factory is not None:
                    self._client = self._client_factory()
                else:
                    import anthropic
                    self._client = anthropic.Anthropic(max_retries=2)
            return self._client

    def rewriter(self) -> Any:
        """The query rewriter (Claude API, same client; model `rewrite_model`), shared across requests."""
        if not self.rewrite:
            return None
        if self._rewriter is None:
            from gita_search.rewrite import ClaudeRewriter
            client = self.client  # the same (lazily created) client as the agent
            with self._lock:
                if self._rewriter is None:
                    self._rewriter = ClaudeRewriter(client=client, model=self.rewrite_model)
        return self._rewriter

    def session(self, ctx: RequestContext) -> ApiSession:
        return ApiSession(self, ctx)


class ApiSession:
    def __init__(self, backend: ApiBackend, ctx: RequestContext):
        self.b = backend
        self.ctx = ctx
        self.messages: list[dict[str, Any]] = history_messages(ctx.history, ctx.question)
        self.direct_mode = False
        ctx.model = backend.model

        def on_rewrite_usage(u: dict) -> None:
            ctx.usage.add(u.get("model") or backend.model, _tokens(u.get("tokens") or {}), rewrite=True)

        self.tools = ToolExecutor(backend.search, rewriter=backend.rewriter(),
                                  rewrite_context=ctx.rewrite_context + [f"User: {ctx.question}"],
                                  on_usage=on_rewrite_usage)
        self._last_status: tuple[str, str | None] | None = None

    # ------------------------------------------------------------------ helpers

    def _emit(self, stage: str, detail: str | None = None) -> None:
        if (stage, detail) != self._last_status:
            self._last_status = (stage, detail)
            self.ctx.emit(Status(stage=stage, detail=detail))  # type: ignore[arg-type]

    def _check(self) -> float:
        if self.ctx.cancelled():
            raise Cancelled()
        remaining = self.ctx.deadline - time.monotonic()
        if remaining <= 0:
            raise Cancelled()
        return remaining

    def _request(self, *, tools: bool, final: bool = False) -> Any:
        remaining = self._check()
        b = self.b
        model = b.direct_model if self.direct_mode else b.model
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": b.max_tokens,
            "system": [
                {"type": "text", "text": CORE_PROMPT, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": self.ctx.system_request},
            ],
            "messages": self.messages,
            "output_config": {"effort": b.direct_effort if self.direct_mode else b.effort},
            "cache_control": {"type": "ephemeral"},
            "timeout": max(5.0, remaining),
        }
        if tools:
            kwargs["tools"] = cached_tools()
            if final:
                kwargs["tool_choice"] = {"type": "none"}
        if b.fallbacks and supports_fallbacks(model):
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
        writing = False
        with b.client.beta.messages.stream(**kwargs) as stream:
            for event in stream:
                if self.ctx.cancelled():
                    raise Cancelled()
                if not writing and _attr(event, "type") == "content_block_start" and \
                        _attr(_attr(event, "content_block"), "type") == "text":
                    writing = True
                    self._emit("writing")
            msg = stream.get_final_message()
        served = _attr(msg, "model") or model
        self.ctx.usage.add_api(served, _attr(msg, "usage"))
        if served != model:
            self.ctx.model = served
        if _attr(msg, "stop_reason") == "refusal":
            details = _attr(msg, "stop_details")
            raise AgentFailure("pipeline_failed", f"model refusal: {_attr(details, 'category')}")
        return msg

    @staticmethod
    def _text(msg: Any) -> str:
        return "".join(_attr(b, "text", "") for b in _attr(msg, "content", []) or []
                       if _attr(b, "type") == "text").strip()

    # ------------------------------------------------------------------ agent loop

    def _loop(self) -> str:
        ctx = self.ctx
        while True:
            final = ctx.tool_rounds >= MAX_TOOL_ROUNDS
            msg = self._request(tools=True, final=final)
            content = _attr(msg, "content", []) or []
            self.messages.append({"role": "assistant", "content": content})
            uses = [c for c in content if _attr(c, "type") == "tool_use"]
            if _attr(msg, "stop_reason") == "tool_use" and uses and not final:
                ctx.tool_rounds += 1
                results: list[dict[str, Any]] = []
                for u in uses:
                    self._check()
                    name = _attr(u, "name")
                    args = _attr(u, "input") or {}
                    ctx.tool_calls.append(name)
                    stage, detail = status_for(name, args)
                    if stage:
                        self._emit(stage, detail)
                    out = self.tools.run(name, args)
                    block: dict[str, Any] = {"type": "tool_result", "tool_use_id": _attr(u, "id"),
                                             "content": out.content}
                    if out.is_error:
                        block["is_error"] = True
                    results.append(block)
                if ctx.tool_rounds >= MAX_TOOL_ROUNDS:
                    ctx.forced_final_answer = True
                    results.append({"type": "text", "text": FINAL_ANSWER_PROMPT})
                self.messages.append({"role": "user", "content": results})
                continue
            text = self._text(msg)
            if not text:
                raise AgentFailure("pipeline_failed",
                                   f"empty answer (stop_reason={_attr(msg, 'stop_reason')})")
            return text

    def answer(self) -> str:
        return self._loop()

    def retry(self, problems: str, previous: str) -> str:
        self.messages.append({"role": "user", "content": RETRY_PROMPT.replace("{problems}", problems)})
        if self.direct_mode:
            return self._single()
        return self._loop()

    def direct(self, prompt: str) -> str:
        self.direct_mode = True
        self.messages[-1] = {"role": "user", "content": prompt}
        return self._single()

    def _single(self) -> str:
        msg = self._request(tools=False)
        self.messages.append({"role": "assistant", "content": _attr(msg, "content", []) or []})
        text = self._text(msg)
        if not text:
            raise AgentFailure("pipeline_failed", f"empty answer (stop_reason={_attr(msg, 'stop_reason')})")
        return text


def _tokens(api_tokens: dict) -> dict[str, int]:
    from .usage import tokens_from_api
    return tokens_from_api(api_tokens)
