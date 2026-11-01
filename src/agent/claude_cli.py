"""Agent backend: `claude -p` with only the gita MCP server, capped at MAX_TOOL_ROUNDS tool rounds.

One call = one agent attempt:

1. `claude -p` runs with the system prompt in prompt.py, only the mcp__gita__* tools, and
   `--max-turns MAX_TOOL_ROUNDS`. A tool round is one assistant turn that calls tools (parallel
   calls in one turn count as one round). If the agent answers within the limit, that's the answer.
2. If the agent still wants tools after MAX_TOOL_ROUNDS rounds, the CLI stops it
   (`error_max_turns`). The same session is then resumed once with every tool disallowed and
   FINAL_ANSWER_PROMPT, so the agent must answer from the verses it has already read.

Every call records its tool calls, time, tokens and cost in `last_call` (and, when
`transcript_dir` is set, the raw stream-json output of each process). The cost includes query
rewriting done by the search tools: the MCP server logs it to $GITA_USAGE_LOG, which is set
to a file per call.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from .prompt import FINAL_ANSWER_PROMPT, MAX_TOOL_ROUNDS, SYSTEM_PROMPT

REPO_ROOT = Path(__file__).resolve().parents[2]
GITA_MCP_SCRIPT = REPO_ROOT / "scripts" / "mcp" / "gita.sh"
DEFAULT_MODEL = os.environ.get("GITA_AGENT_MODEL", "claude-opus-5-5")
TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
# The CLI's per-model usage (result["modelUsage"]) -> our names. cache_creation_1h is the part of
# cache_creation written with the 1-hour TTL (priced 2x input instead of 1.25x).
_MODEL_USAGE_KEYS = {"inputTokens": "input", "outputTokens": "output", "cacheReadInputTokens": "cache_read",
                     "cacheCreationInputTokens": "cache_creation",
                     "cacheCreationEphemeral1hInputTokens": "cache_creation_1h"}
MODEL_TOKEN_KEYS = tuple(_MODEL_USAGE_KEYS.values())


def model_tokens(model_usage: dict | None) -> dict[str, dict[str, int]]:
    """CLI `modelUsage` ({model: {inputTokens, ...}}) -> {model: {input, output, cache_read,
    cache_creation, cache_creation_1h}}. Every model the CLI process called is listed."""
    out: dict[str, dict[str, int]] = {}
    for model, u in (model_usage or {}).items():
        if isinstance(u, dict):
            out[str(model)] = {ours: int(u.get(theirs) or 0) for theirs, ours in _MODEL_USAGE_KEYS.items()}
    return out


def merge_model_tokens(*parts: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for part in parts:
        for model, toks in (part or {}).items():
            acc = out.setdefault(model, dict.fromkeys(MODEL_TOKEN_KEYS, 0))
            for k in MODEL_TOKEN_KEYS:
                acc[k] += int(toks.get(k) or 0)
    return out


class AgentError(RuntimeError):
    pass


def parse_stream(stdout: str) -> dict:
    """Tool calls, rounds, usage, cost and the result from one `claude -p` stream-json output."""
    rounds: dict[str, list[dict]] = {}  # assistant message id -> tool calls in that turn
    result = None
    for line in stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "assistant":
            msg = d.get("message") or {}
            for c in msg.get("content") or []:
                if c.get("type") == "tool_use":
                    rounds.setdefault(msg.get("id") or str(len(rounds)), []).append(
                        {"name": c.get("name"), "input": c.get("input")})
        elif d.get("type") == "result":
            result = d
    usage = (result or {}).get("usage") or {}
    return {
        "tool_calls": [c for calls in rounds.values() for c in calls],
        "tool_rounds": len(rounds),
        "tokens": {k: int(usage.get(k) or 0) for k in TOKEN_KEYS},
        "cost_usd": float((result or {}).get("total_cost_usd") or 0.0),
        "api_ms": int((result or {}).get("duration_api_ms") or 0),
        "model_tokens": model_tokens((result or {}).get("modelUsage")),
        "result": result,
    }


def _read_usage(path: Path) -> dict:
    """Sum the query-rewriting usage lines the MCP server wrote during this call."""
    out: dict[str, Any] = {"calls": 0, "cost_usd": 0.0, "tokens": dict.fromkeys(TOKEN_KEYS, 0), "cost_unknown": 0,
                           "model_tokens": {}}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        out["calls"] += 1
        if d.get("cost_usd") is None:
            out["cost_unknown"] += 1
        else:
            out["cost_usd"] += float(d["cost_usd"])
        for k in TOKEN_KEYS:
            out["tokens"][k] += int((d.get("tokens") or {}).get(k) or 0)
        if d.get("model_usage"):
            per_model = model_tokens(d["model_usage"])
        else:  # older lines: attribute the tokens to the line's model
            t = d.get("tokens") or {}
            per_model = {str(d.get("model") or "unknown"): {
                "input": int(t.get("input_tokens") or 0), "output": int(t.get("output_tokens") or 0),
                "cache_read": int(t.get("cache_read_input_tokens") or 0),
                "cache_creation": int(t.get("cache_creation_input_tokens") or 0), "cache_creation_1h": 0}}
        out["model_tokens"] = merge_model_tokens(out["model_tokens"], per_model)
    out["cost_usd"] = round(out["cost_usd"], 6)
    return out


class ClaudeCLIAgent:
    def __init__(self, model: str = DEFAULT_MODEL, claude_bin: str = "claude", timeout: float = 900,
                 system_prompt: str = SYSTEM_PROMPT, max_tool_rounds: int = MAX_TOOL_ROUNDS,
                 transcript_dir: str | Path | None = None, env: dict | None = None,
                 final_prompt: str = FINAL_ANSWER_PROMPT,
                 on_event: Callable[[dict], None] | None = None,
                 cancelled: Callable[[], bool] | None = None):
        """`on_event`: called with every stream-json line as it arrives (for live progress), and
        `cancelled`: polled while the process runs; returning True kills it."""
        self.final_prompt = final_prompt
        self.on_event = on_event
        self.cancelled = cancelled
        self.model = model
        self.claude_bin = claude_bin
        self.timeout = timeout
        self.system_prompt = system_prompt
        self.max_tool_rounds = max_tool_rounds
        self.transcript_dir = Path(transcript_dir) if transcript_dir else None
        self.env = env
        self.calls = 0
        self.last_call: dict | None = None

    def _run(self, cmd: list[str], cwd: str, tag: str, extra_env: dict | None = None) -> dict:
        env = dict(os.environ, **(self.env or {}), **(extra_env or {}))
        try:
            if self.on_event is None and self.cancelled is None:
                proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=self.timeout,
                                      stdin=subprocess.DEVNULL, env=env)
            else:
                proc = self._run_live(cmd, cwd, env)
        except FileNotFoundError as e:
            raise AgentError(f"Claude Code CLI not found ({self.claude_bin!r})") from e
        except subprocess.TimeoutExpired as e:
            raise AgentError(f"agent timed out after {self.timeout}s") from e
        if self.transcript_dir:
            self.transcript_dir.mkdir(parents=True, exist_ok=True)
            (self.transcript_dir / f"call{self.calls}.{tag}.jsonl").write_text(proc.stdout)
        out = parse_stream(proc.stdout)
        if out["result"] is None:
            raise AgentError(f"agent returned no result (exit {proc.returncode}): {proc.stderr[-2000:]}")
        return out

    def _run_live(self, cmd: list[str], cwd: str, env: dict) -> subprocess.CompletedProcess:
        """Like subprocess.run, but hands each stdout line to on_event as it arrives and kills the
        process on timeout or cancellation."""
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                stdin=subprocess.DEVNULL, env=env)
        err: list[str] = []
        t_err = threading.Thread(target=lambda: err.append(proc.stderr.read() if proc.stderr else ""),
                                 daemon=True)
        t_err.start()
        deadline = time.monotonic() + self.timeout
        stop = threading.Event()

        def watchdog() -> None:
            while not stop.wait(0.5):
                if time.monotonic() > deadline or (self.cancelled and self.cancelled()):
                    proc.kill()
                    return

        threading.Thread(target=watchdog, daemon=True).start()
        lines: list[str] = []
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                lines.append(line)
                if self.on_event:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    self.on_event(d)
            proc.wait()
        finally:
            stop.set()
        t_err.join(timeout=5)
        if time.monotonic() > deadline:
            raise subprocess.TimeoutExpired(cmd, self.timeout)
        return subprocess.CompletedProcess(cmd, proc.returncode, "".join(lines), "".join(err))

    def __call__(self, prompt: str) -> str:
        self.calls += 1
        t0 = time.time()
        session = str(uuid.uuid4())
        mcp_config = {"mcpServers": {"gita": {"command": "bash", "args": [str(GITA_MCP_SCRIPT)]}}}
        self.last_call = None
        with tempfile.TemporaryDirectory(prefix="gita-agent-") as tmp:
            cfg = Path(tmp) / "mcp.json"
            cfg.write_text(json.dumps(mcp_config))
            usage_log = Path(tmp) / "usage.jsonl"
            extra = {"GITA_USAGE_LOG": str(usage_log)}
            common = [
                "--model", self.model,
                "--system-prompt", self.system_prompt,
                "--tools", "",
                "--mcp-config", str(cfg), "--strict-mcp-config",
                "--setting-sources", "",
                "--output-format", "stream-json", "--verbose",
            ]
            main = self._run([self.claude_bin, "-p", prompt, "--session-id", session, *common,
                              "--allowedTools", "mcp__gita__*",
                              "--max-turns", str(self.max_tool_rounds)], tmp, "main", extra)
            parts = [main]
            res = main["result"]
            forced = False
            if res.get("subtype") == "error_max_turns":
                forced = True
                final = self._run([self.claude_bin, "-p", self.final_prompt, "--resume", session, *common,
                                   "--disallowedTools", "mcp__gita__*", "--max-turns", "1"], tmp, "final",
                                  extra)
                parts.append(final)
                res = final["result"]
            rewrites = _read_usage(usage_log)
        self.last_call = {
            "tool_calls": [c for p in parts for c in p["tool_calls"]],
            "tool_rounds": sum(p["tool_rounds"] for p in parts),
            "forced_final_answer": forced,
            "seconds": round(time.time() - t0, 2),
            "tokens": {k: sum(p["tokens"][k] for p in parts) + rewrites["tokens"][k] for k in TOKEN_KEYS},
            "cost_usd": round(sum(p["cost_usd"] for p in parts) + rewrites["cost_usd"], 6),
            "agent_cost_usd": round(sum(p["cost_usd"] for p in parts), 6),
            "rewrite": rewrites,
            "model": self.model,
            # tokens per model actually called: the agent process(es) and query rewriting
            "agent_model_tokens": merge_model_tokens(*(p["model_tokens"] for p in parts)),
            "model_tokens": merge_model_tokens(*(p["model_tokens"] for p in parts), rewrites["model_tokens"]),
        }
        if res.get("is_error") or res.get("subtype") != "success" or not res.get("result"):
            raise AgentError(f"agent failed: {res.get('subtype')}: {str(res.get('result'))[:2000]}")
        return res["result"]
