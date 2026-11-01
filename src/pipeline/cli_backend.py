"""Backend `cli`: the same prompts and rules through the Claude Code CLI (local dev / eval only).

- The agent is agent.claude_cli.ClaudeCLIAgent: `claude -p` with only the gita MCP server, capped
  at MAX_TOOL_ROUNDS tool rounds, then a forced final answer with tools disallowed.
- System prompt = CORE_PROMPT + the request block (one string: the CLI has no cache control).
- History is flattened into the prompt (prompts.flatten_history).
- The MCP server runs with GITA_LEAN_RESULTS=1 (lean tool results), GITA_DB (the configured
  database) and GITA_REWRITE_CONTEXT (recent messages, for query rewriting).
- Progress: stream-json lines are parsed as they arrive and turned into Status events.
- Direct lookup: one `claude -p` call with no tools.
- Models: every call is its own `claude -p --model ...` process, so each step can use its own model:
  `model` for the agent loop and its retries, `rewrite_model` for query rewriting (passed to the MCP
  server as GITA_REWRITE_MODEL), `direct_model` for the direct-lookup call and its retry. Both
  default to `model`. Token usage is recorded per model from the CLI's `modelUsage`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from typing import Any

from agent.claude_cli import TOKEN_KEYS, AgentError, ClaudeCLIAgent, model_tokens

from .backend import Cancelled, RequestContext
from .errors import AgentFailure
from .interface import Status
from .prompts import CLI_RETRY_PROMPT, CORE_PROMPT, FINAL_ANSWER_PROMPT, MAX_TOOL_ROUNDS, flatten_history

_SEARCH = {"keyword_search", "semantic_search", "hybrid_search"}
_TOKEN_MAP = {"input_tokens": "input", "output_tokens": "output",
              "cache_read_input_tokens": "cache_read", "cache_creation_input_tokens": "cache_creation"}


def _tokens(cli_tokens: dict) -> dict[str, int]:
    return {_TOKEN_MAP[k]: int(cli_tokens.get(k) or 0) for k in TOKEN_KEYS}


def _failure(e: AgentError) -> AgentFailure:
    msg = str(e)
    if "not found" in msg:
        return AgentFailure("service_unavailable", msg)
    if "timed out" in msg:
        return AgentFailure("timeout", msg)
    return AgentFailure("pipeline_failed", msg)


class CliBackend:
    name = "cli"

    def ready(self) -> bool:
        """Cheap configuration check: the Claude Code CLI binary can be found."""
        return shutil.which(self.claude_bin) is not None

    def __init__(self, model: str, db_path: str, claude_bin: str = "claude", rewrite: bool | None = None,
                 rewrite_model: str | None = None, direct_model: str | None = None):
        self.model = model
        self.rewrite_model = rewrite_model or model
        self.direct_model = direct_model or model
        self.db_path = db_path
        self.claude_bin = claude_bin
        self.rewrite = rewrite

    def session(self, ctx: RequestContext) -> CliSession:
        return CliSession(self, ctx)


class CliSession:
    def __init__(self, backend: CliBackend, ctx: RequestContext):
        self.b = backend
        self.ctx = ctx
        self.system = CORE_PROMPT + "\n\n" + ctx.system_request
        self.direct_mode = False
        self.direct_prompt = ""
        ctx.model = backend.model
        self._last: tuple[str, str | None] | None = None

    def _emit(self, stage: str, detail: str | None = None) -> None:
        if (stage, detail) != self._last:
            self._last = (stage, detail)
            self.ctx.emit(Status(stage=stage, detail=detail))  # type: ignore[arg-type]

    def _remaining(self) -> float:
        if self.ctx.cancelled():
            raise Cancelled()
        r = self.ctx.deadline - time.monotonic()
        if r <= 0:
            raise Cancelled()
        return r

    def _on_event(self, d: dict) -> None:
        if d.get("type") != "assistant":
            return
        for c in (d.get("message") or {}).get("content") or []:
            if c.get("type") == "tool_use":
                name = str(c.get("name", "")).removeprefix("mcp__gita__")
                inp = c.get("input") or {}
                if name in _SEARCH:
                    self._emit("searching")
                elif name == "get_verse":
                    self._emit("reading", str(inp.get("id")))
                elif name == "get_range":
                    ch, a, z = inp.get("chapter"), inp.get("start"), inp.get("end")
                    self._emit("reading", f"{ch}.{a}" if a == z else f"{ch}.{a}-{ch}.{z}")
            elif c.get("type") == "text":
                self._emit("writing")

    def _agent(self) -> ClaudeCLIAgent:
        env = {"GITA_LEAN_RESULTS": "1", "GITA_DB": str(self.b.db_path),
               "GITA_REWRITE_MODEL": self.b.rewrite_model,
               "GITA_REWRITE_CONTEXT": json.dumps(self.ctx.rewrite_context + [f"User: {self.ctx.question}"],
                                                  ensure_ascii=False)}
        if self.b.rewrite is not None:
            env["GITA_REWRITE"] = "1" if self.b.rewrite else "0"
        return ClaudeCLIAgent(model=self.b.model, claude_bin=self.b.claude_bin, timeout=self._remaining(),
                              system_prompt=self.system, max_tool_rounds=MAX_TOOL_ROUNDS, env=env,
                              final_prompt=FINAL_ANSWER_PROMPT, on_event=self._on_event,
                              cancelled=self.ctx.cancelled)

    def _run_agent(self, prompt: str) -> str:
        agent = self._agent()
        try:
            return agent(prompt)
        except AgentError as e:
            if self.ctx.cancelled():
                raise Cancelled() from e
            raise _failure(e) from e
        finally:
            st = agent.last_call or {}
            if st:
                self.ctx.tool_calls += [str(c.get("name", "")).removeprefix("mcp__gita__")
                                        for c in st.get("tool_calls") or []]
                self.ctx.tool_rounds += int(st.get("tool_rounds") or 0)
                self.ctx.forced_final_answer |= bool(st.get("forced_final_answer"))
                self.ctx.usage.add(self.b.model, _tokens(st.get("tokens") or {}),
                                   cost_usd=float(st.get("cost_usd") or 0.0),
                                   by_model=st.get("model_tokens") or None,
                                   rewrite_by_model=(st.get("rewrite") or {}).get("model_tokens") or None)
                self.ctx.usage.rewrite_calls += int((st.get("rewrite") or {}).get("calls") or 0)

    def answer(self) -> str:
        self._emit("searching")
        return self._run_agent(flatten_history(self.ctx.history, self.ctx.question))

    def retry(self, problems: str, previous: str) -> str:
        if self.direct_mode:
            prompt = CLI_RETRY_PROMPT.replace("{problems}", problems).replace(
                "{question}", self.direct_prompt).replace("{answer}", previous)
            return self._complete(prompt)
        prompt = CLI_RETRY_PROMPT.replace("{problems}", problems).replace(
            "{question}", self.ctx.question).replace("{answer}", previous)
        return self._run_agent(flatten_history(self.ctx.history, prompt))

    def direct(self, prompt: str) -> str:
        self.direct_mode = True
        self.direct_prompt = prompt
        return self._complete(flatten_history(self.ctx.history, prompt))

    def _complete(self, prompt: str) -> str:
        """One model call with no tools."""
        timeout = self._remaining()
        self._emit("writing")
        cmd = [self.b.claude_bin, "-p", prompt, "--model", self.b.direct_model, "--system-prompt", self.system,
               "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--max-turns", "1",
               "--output-format", "json", "--no-session-persistence"]
        with tempfile.TemporaryDirectory(prefix="gita-direct-") as tmp:
            try:
                p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=timeout,
                                   stdin=subprocess.DEVNULL, env=dict(os.environ))
            except FileNotFoundError as e:
                raise AgentFailure("service_unavailable", f"Claude Code CLI not found: {e}") from e
            except subprocess.TimeoutExpired as e:
                raise Cancelled() from e
        try:
            out: dict[str, Any] = json.loads(p.stdout)
        except ValueError as e:
            raise AgentFailure("pipeline_failed",
                               f"CLI returned no JSON (exit {p.returncode}): {p.stderr[-1000:]}") from e
        self.ctx.usage.add(self.b.direct_model, _tokens(out.get("usage") or {}),
                           cost_usd=float(out.get("total_cost_usd") or 0.0),
                           by_model=model_tokens(out.get("modelUsage")) or None)
        text = out.get("result")
        if out.get("is_error") or not isinstance(text, str) or not text.strip():
            raise AgentFailure("pipeline_failed", f"CLI direct call failed: {out.get('subtype')}: {str(text)[:500]}")
        return text.strip()
