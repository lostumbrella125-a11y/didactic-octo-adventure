"""question -> agent -> validator -> renderer -> final answer.

1. The agent writes an answer with verse placeholders.
2. The validator checks the text outside placeholders. If it finds verse text there, the agent
   gets one more try with the list of problems (`retries`, default 1).
3. If the answer still fails, every offending span is removed (validator.redact), so unverified
   verse text is never shown.
4. The renderer replaces placeholders with exact text from data/gita.sqlite.

Every answer logs its cost (logger "gita.runner", INFO, and `RunResult.metrics` in the log
record): tool calls, tool rounds, time, tokens and estimated cost, summed over all agent attempts.
The agent reports its own numbers in `agent.last_call` (see claude_cli.py); an agent without it
(e.g. a test stub) reports only time.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable

from render import Renderer, RenderEvent, VerseStore, default_store
from validator import Issue, Validator, feedback, redact
from validator.checks import SILENT_CODES

from .prompt import RETRY_TEMPLATE

log = logging.getLogger("gita.runner")

Agent = Callable[[str], str]

REDACTED_NOTE = ("\n\n*Some text in this answer was removed because it looked like verse text that "
                 "did not come from the database.*")


@dataclass
class RunResult:
    question: str
    final: str
    attempts: list[str] = field(default_factory=list)  # raw agent answers, in order
    issues: list[list[Issue]] = field(default_factory=list)  # validator issues per attempt
    redacted: bool = False
    render_events: list[RenderEvent] = field(default_factory=list)
    cited: list[str] = field(default_factory=list)
    attempt_stats: list[dict] = field(default_factory=list)  # agent.last_call per attempt
    seconds: float = 0.0  # wall time for the whole answer (agent, checks, rendering)

    @property
    def metrics(self) -> dict:
        """Per-answer cost: tool calls, time, tokens, estimated cost (all attempts summed)."""
        st = self.attempt_stats
        tokens: dict[str, int] = {}
        for a in st:
            for k, v in (a.get("tokens") or {}).items():
                tokens[k] = tokens.get(k, 0) + int(v)
        return {
            "attempts": len(self.attempts),
            "tool_calls": sum(len(a.get("tool_calls") or []) for a in st),
            "tool_rounds": sum(int(a.get("tool_rounds") or 0) for a in st),
            "forced_final_answer": any(a.get("forced_final_answer") for a in st),
            "seconds": round(self.seconds, 2),
            "agent_seconds": round(sum(float(a.get("seconds") or 0) for a in st), 2),
            "tokens": tokens,
            "total_tokens": sum(tokens.values()),
            "cost_usd": round(sum(float(a.get("cost_usd") or 0) for a in st), 6),
            "rewrite_calls": sum(int((a.get("rewrite") or {}).get("calls") or 0) for a in st),
            "rewrite_cost_usd": round(sum(float((a.get("rewrite") or {}).get("cost_usd") or 0) for a in st), 6),
        }

    def log_record(self) -> dict:
        return {
            "question": self.question,
            "attempts": self.attempts,
            "issues": [[i.__dict__ for i in a] for a in self.issues],
            "redacted": self.redacted,
            "render_events": [e.__dict__ for e in self.render_events],
            "cited": self.cited,
            "final": self.final,
            "metrics": self.metrics,
            "attempt_stats": self.attempt_stats,
        }


def answer(question: str, agent: Agent | None = None, store: VerseStore | None = None,
           retries: int = 1) -> RunResult:
    if agent is None:
        from .claude_cli import ClaudeCLIAgent
        agent = ClaudeCLIAgent()
    store = store or default_store()
    validator = Validator(store)
    renderer = Renderer(store)

    t0 = time.time()
    res = RunResult(question=question, final="")
    prompt = question
    for attempt in range(retries + 1):
        try:
            raw = agent(prompt)
        finally:
            stats = getattr(agent, "last_call", None)
            if isinstance(stats, dict):
                res.attempt_stats.append(dict(stats))
                setattr(agent, "last_call", None)  # noqa: B010 - agents are plain callables
        check = validator.validate(raw)
        res.attempts.append(raw)
        res.issues.append(check.issues)
        for i in check.issues:
            log.log(logging.WARNING if i.severity == "error" else logging.INFO,
                    "attempt %d: %s %s: %r", attempt + 1, i.severity, i.code, i.excerpt[:120])
        if check.ok:
            break
        if attempt < retries:
            prompt = RETRY_TEMPLATE.format(problems=feedback(check), question=question, answer=raw)
    else:
        raw = redact(raw, check)
        # the note is for removed verse text; sentences about stored-text problems just go
        res.redacted = any(i.code not in SILENT_CODES for i in check.errors)
        log.warning("answer still invalid after %d attempt(s); offending text removed", retries + 1)

    rendered = renderer.render(raw)
    res.render_events = rendered.events
    res.cited = rendered.cited
    res.final = rendered.text + (REDACTED_NOTE if res.redacted else "")
    res.seconds = time.time() - t0
    m = res.metrics
    log.info("answer: %d attempt(s), %d tool call(s) in %d round(s)%s, %.1fs, %d tokens, ~$%.4f",
             m["attempts"], m["tool_calls"], m["tool_rounds"],
             " (final answer forced)" if m["forced_final_answer"] else "", m["seconds"],
             m["total_tokens"], m["cost_usd"])
    return res
