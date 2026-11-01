"""LLM query rewriting: a life situation -> 3-5 Gita concepts phrased the way Besant's 1922
translation phrases them.

"I'm angry at my mom" shares few words with "wrath", "speech causing no annoyance" or "equal-minded",
so neither keyword nor embedding search finds those verses well. `ClaudeRewriter` asks Claude for
those phrasings; `GitaSearch.hybrid_search(..., rewrite=True)` searches each one plus the original
question and fuses the results.

Query rewriting is ON by default (GitaSearch reads GITA_REWRITE; set it to 0 to turn it off).
`default_rewriter()` picks the backend: `ClaudeRewriter` (Anthropic API) when ANTHROPIC_API_KEY is
set, otherwise `CLIRewriter` (the same request through an authenticated Claude Code CLI) when
`claude` is installed. GITA_REWRITER=api|cli forces one.

Any callable `str -> list[str]` can stand in for `ClaudeRewriter` (tests use a stub). The
built-in rewriters also accept `context=[...]`: the last few messages of the conversation (oldest
first), so that follow-ups resolve; the queries are always English, whatever the input language.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading

from .core import GitaError

DEFAULT_MODEL = os.environ.get("GITA_REWRITE_MODEL", "claude-opus-5-5")
MAX_REWRITES = 5

SYSTEM_PROMPT = """\
You turn a person's question or life situation into search queries for the Bhagavad Gita in Annie \
Besant's 1922 English translation.

Write 3 to 5 short queries (3-12 words each). Each names one Gita concept that bears on the \
situation, phrased in the vocabulary Besant uses, so the words will appear in her translation. \
Prefer her words to modern ones: "wrath" not "rage", "desire" and "attachment", "the fruit of \
action", "duty" or "one's own duty", "equal-minded" or "balanced", "pleasure and pain", "the \
senses" and "sense-objects", "the Self", "the embodied", "the wise", "renunciation", "devotion", \
"steadfast", "the restless mind", "delusion", "sorrow", "fear". Cover different angles of the \
situation instead of rephrasing one idea. Do not quote verses, cite verse numbers or answer the \
question.

The situation (and the conversation before it, when given) may be written in any language: \
English, Hindi, Hinglish (Hindi in Latin letters), Marathi, Tamil, Telugu, Kannada, Malayalam, \
Bengali, Gujarati or another. Always write the queries in English, in Besant's vocabulary. When \
the situation is a follow-up ("what did she say next?", "explain that verse more"), use the \
conversation to work out who or what it refers to, and write queries about that.

Example
Situation: I'm angry at my mom
Queries:
- anger and wrath, the gate of hell
- speech causing no annoyance, truthful, pleasant and beneficial
- duty to family and one's own duty
- equal-minded in pleasure and pain, friend and foe
- desire gives rise to wrath, wrath to delusion"""

_SCHEMA = {
    "type": "object",
    "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
    "required": ["queries"],
    "additionalProperties": False,
}


USAGE_LOG_ENV = "GITA_USAGE_LOG"


def log_usage(kind: str, **fields) -> None:
    """Append one JSON line to $GITA_USAGE_LOG, if set. The agent sets it so the cost of query
    rewriting (which runs inside the MCP server process) is counted in each answer's metrics."""
    path = os.environ.get(USAGE_LOG_ENV)
    if not path:
        return
    line = json.dumps({"kind": kind, **fields}, ensure_ascii=False) + "\n"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
    except OSError:
        pass


MAX_CONTEXT_MESSAGES = 6
MAX_CONTEXT_CHARS = 600


def rewrite_message(query: str, context: list[str] | None = None) -> str:
    """The user message sent to the rewriter: optional conversation context, then the situation."""
    lines = [m.strip()[:MAX_CONTEXT_CHARS] for m in (context or [])[-MAX_CONTEXT_MESSAGES:]
             if isinstance(m, str) and m.strip()]
    if not lines:
        return f"Situation: {query}"
    convo = "\n".join(f"- {m}" for m in lines)
    return f"Conversation so far (context only, oldest first):\n{convo}\n\nSituation: {query}"


class RewriteError(GitaError, RuntimeError):
    """The rewriting step failed (no credentials, API error, refusal, unusable output)."""


def clean_rewrites(original: str, rewrites: list[str]) -> list[str]:
    """Strip, drop empties and duplicates (including the original question), keep at most 5."""
    seen = {original.strip().lower()}
    out: list[str] = []
    for q in rewrites:
        if not isinstance(q, str):
            continue
        q = q.strip().lstrip("-*• ").strip()
        if q and q.lower() not in seen:
            seen.add(q.lower())
            out.append(q)
    return out[:MAX_REWRITES]


class ClaudeRewriter:
    """Rewrites a query with the Claude API. Results are cached per query string."""

    def __init__(self, client=None, model: str = DEFAULT_MODEL):
        self._client = client
        self.model = model
        self._cache: dict[str, list[str]] = {}
        self._lock = threading.Lock()

    @property
    def client(self):
        if self._client is None:
            try:
                import anthropic
            except ImportError as e:  # pragma: no cover - depends on environment
                raise RewriteError(
                    "query rewriting needs the anthropic package; run `pip install -r requirements.txt`"
                ) from e
            self._client = anthropic.Anthropic()
        return self._client

    def __call__(self, query: str, context: list[str] | None = None, on_usage=None) -> list[str]:
        """`context`: recent conversation messages, oldest first. `on_usage(dict)` is called with
        the request's model and token usage (not for cache hits)."""
        key = rewrite_message(query, context)
        with self._lock:
            if key in self._cache:
                return list(self._cache[key])
        rewrites = clean_rewrites(query, self._request(query, context, on_usage))
        if not rewrites:
            raise RewriteError(f"query rewriting returned no usable queries for {query!r}")
        with self._lock:
            self._cache[key] = rewrites
        return list(rewrites)

    def _request(self, query: str, context: list[str] | None = None, on_usage=None) -> list[str]:
        try:
            import anthropic
        except ImportError:  # pragma: no cover
            anthropic = None
        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=2048,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": rewrite_message(query, context)}],
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": _SCHEMA},
                },
                # If a safety classifier declines, the API retries on a fallback model
                # (not available on Haiku models).
                **({} if self.model.startswith("claude-haiku") else
                   {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}),
            )
        except Exception as e:
            # TypeError: the SDK found no credentials (ANTHROPIC_API_KEY or `ant auth login`)
            api_error = anthropic is not None and isinstance(e, anthropic.AnthropicError)
            if not (api_error or isinstance(e, TypeError)):
                raise
            raise RewriteError(
                f"query rewriting failed ({e}); set ANTHROPIC_API_KEY, or search with rewrite=False"
            ) from e
        u = getattr(response, "usage", None)
        tokens = {k: int(getattr(u, k, 0) or 0) for k in
                  ("input_tokens", "output_tokens", "cache_read_input_tokens",
                   "cache_creation_input_tokens")}
        log_usage("rewrite", backend="api", model=self.model, cost_usd=None, tokens=tokens)
        if on_usage is not None:
            on_usage({"model": getattr(response, "model", None) or self.model, "tokens": tokens})
        if response.stop_reason == "refusal":
            raise RewriteError(f"query rewriting was declined for {query!r}")
        text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
        try:
            queries = json.loads(text)["queries"]
        except (ValueError, KeyError, TypeError) as e:
            raise RewriteError(f"query rewriting returned unparseable output: {text[:200]!r}") from e
        if not isinstance(queries, list):
            raise RewriteError("query rewriting returned no list of queries")
        return queries


class CLIRewriter:
    """Same request as ClaudeRewriter (model, SYSTEM_PROMPT, "Situation: ..." message, JSON schema,
    low effort, clean_rewrites), sent through the Claude Code CLI (`claude -p`) with no tools.
    For machines with an authenticated CLI but no ANTHROPIC_API_KEY. Results are cached per query."""

    def __init__(self, model: str = DEFAULT_MODEL, claude_bin: str = "claude", tries: int = 3,
                 timeout: int = 300):
        self.model, self.claude_bin, self.tries, self.timeout = model, claude_bin, tries, timeout
        self._cache: dict[str, list[str]] = {}
        self._lock = threading.Lock()
        self.cost_usd = 0.0  # total spent by this rewriter (from the CLI's reports)

    def __call__(self, query: str, context: list[str] | None = None, on_usage=None) -> list[str]:
        key = rewrite_message(query, context)
        with self._lock:
            if key in self._cache:
                return list(self._cache[key])
        last = None
        for _ in range(self.tries):
            with tempfile.TemporaryDirectory(prefix="gita-rewrite-") as tmp:
                try:
                    p = subprocess.run(
                        [self.claude_bin, "-p", rewrite_message(query, context), "--model", self.model,
                         "--system-prompt", SYSTEM_PROMPT, "--tools", "", "--setting-sources", "",
                         "--effort", "low", "--json-schema", json.dumps(_SCHEMA),
                         "--output-format", "json", "--no-session-persistence"],
                        cwd=tmp, capture_output=True, text=True, timeout=self.timeout,
                        stdin=subprocess.DEVNULL)
                except (OSError, subprocess.TimeoutExpired) as e:
                    last = str(e)
                    continue
            try:
                out = json.loads(p.stdout)
                cost = float(out.get("total_cost_usd") or 0)
                self.cost_usd += cost
                u = out.get("usage") or {}
                log_usage("rewrite", backend="cli", model=self.model, cost_usd=cost,
                          seconds=round((out.get("duration_ms") or 0) / 1000, 2),
                          model_usage=out.get("modelUsage"),
                          tokens={k: int(u.get(k) or 0) for k in
                                  ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                   "cache_creation_input_tokens")})
                if on_usage is not None:
                    on_usage({"model": self.model, "cost_usd": cost,
                              "tokens": {k: int(u.get(k) or 0) for k in
                                         ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                          "cache_creation_input_tokens")}})
                so = out.get("structured_output")
                if so is None:
                    so = json.loads(out["result"])
                rewrites = clean_rewrites(query, so["queries"])
            except Exception as e:  # unparseable output: try again
                last = f"{e}: {p.stdout[-300:]} {p.stderr[-300:]}"
                continue
            if rewrites:
                with self._lock:
                    self._cache[key] = rewrites
                return list(rewrites)
            last = "no usable queries"
        raise RewriteError(f"query rewriting through the Claude Code CLI failed for {query!r}: {last}")


def default_rewriter():
    """ClaudeRewriter if an API key is set, else CLIRewriter if the `claude` CLI exists."""
    choice = os.environ.get("GITA_REWRITER", "").strip().lower()
    if choice == "cli":
        return CLIRewriter()
    if choice == "api" or os.environ.get("ANTHROPIC_API_KEY"):
        return ClaudeRewriter()
    if shutil.which("claude"):
        return CLIRewriter()
    return ClaudeRewriter()
