"""question -> agent -> validator -> renderer -> final answer.

1. The agent writes an answer with verse placeholders.
2. The validator checks the text outside placeholders. If it finds verse text there, the agent
   gets one more try with the list of problems (`retries`, default 1).
3. If the answer still fails, every offending span is removed (validator.redact), so unverified
   verse text is never shown.
4. The renderer replaces placeholders with exact text from data/gita.sqlite.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

from render import Renderer, RenderEvent, VerseStore, default_store
from validator import Issue, Validator, feedback, redact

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

    def log_record(self) -> dict:
        return {
            "question": self.question,
            "attempts": self.attempts,
            "issues": [[i.__dict__ for i in a] for a in self.issues],
            "redacted": self.redacted,
            "render_events": [e.__dict__ for e in self.render_events],
            "cited": self.cited,
            "final": self.final,
        }


def answer(question: str, agent: Agent | None = None, store: VerseStore | None = None,
           retries: int = 1) -> RunResult:
    if agent is None:
        from .claude_cli import ClaudeCLIAgent
        agent = ClaudeCLIAgent()
    store = store or default_store()
    validator = Validator(store)
    renderer = Renderer(store)

    res = RunResult(question=question, final="")
    prompt = question
    for attempt in range(retries + 1):
        raw = agent(prompt)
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
        res.redacted = True
        log.warning("answer still invalid after %d attempt(s); offending text removed", retries + 1)

    rendered = renderer.render(raw)
    res.render_events = rendered.events
    res.cited = rendered.cited
    res.final = rendered.text + (REDACTED_NOTE if res.redacted else "")
    return res
