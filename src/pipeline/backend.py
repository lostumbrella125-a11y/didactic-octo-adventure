"""What a backend gets for one request, and what it must provide.

Both backends (api: Anthropic SDK; cli: Claude Code CLI) receive the same prompt parts, built by
prompts.py, and return raw placeholder answers; validation, retries, rendering and events are
done once, by core.GitaPipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol

from .interface import Status, Turn
from .languages import Lang
from .usage import Usage


class Cancelled(Exception):
    """The request timed out or the consumer went away; stop working."""


@dataclass
class RequestContext:
    question: str
    history: list[Turn]
    lang: Lang
    system_request: str  # per-request system block (language, headings, profile)
    emit: Callable[[Status], None]
    usage: Usage
    deadline: float  # time.monotonic() deadline
    cancelled: Callable[[], bool]
    rewrite_context: list[str] = field(default_factory=list)
    # filled in by the session
    tool_calls: list[str] = field(default_factory=list)
    tool_rounds: int = 0
    forced_final_answer: bool = False
    model: str = ""


class Session(Protocol):
    def answer(self) -> str:
        """Agent with tools: the question (with history) -> raw placeholder answer."""
        ...

    def retry(self, problems: str, previous: str) -> str:
        """Another attempt after the validator rejected `previous`."""
        ...

    def direct(self, prompt: str) -> str:
        """One model call without tools (direct verse lookup)."""
        ...


class Backend(Protocol):
    name: str
    model: str

    def session(self, ctx: RequestContext) -> Session:
        ...
