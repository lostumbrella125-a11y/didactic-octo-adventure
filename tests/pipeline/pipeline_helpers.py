"""Shared helpers for the pipeline tests: a scripted fake Anthropic client (no network), pipeline
builders, and conversion of pipeline events to contract JSON for schema checks."""

from __future__ import annotations

import copy
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "docs" / "schemas"))

import check_examples  # noqa: E402

from gita_search import GitaSearch  # noqa: E402
from pipeline.api_backend import ApiBackend  # noqa: E402
from pipeline.config import PipelineConfig  # noqa: E402
from pipeline.core import GitaPipeline  # noqa: E402
from pipeline.interface import (  # noqa: E402
    AnswerRequest,
    Done,
    PipelineError,
    Profile,
    Status,
    TextDelta,
    Turn,
    VerseCardEvent,
)
from render import default_store  # noqa: E402

# ------------------------------------------------------------------ fake Anthropic client


def usage(inp=100, out=50, read=0, write=0):
    return SimpleNamespace(input_tokens=inp, output_tokens=out, cache_read_input_tokens=read,
                           cache_creation_input_tokens=write)


def text_msg(text: str, model: str = "claude-opus-5-5", **u) -> SimpleNamespace:
    return SimpleNamespace(content=[SimpleNamespace(type="thinking", thinking="", signature="sig"),
                                    SimpleNamespace(type="text", text=text)],
                           stop_reason="end_turn", usage=usage(**u), model=model, stop_details=None)


def tool_msg(*calls: tuple[str, dict], **u) -> SimpleNamespace:
    blocks = [SimpleNamespace(type="tool_use", id=f"tu_{i}_{name}", name=name, input=inp)
              for i, (name, inp) in enumerate(calls)]
    return SimpleNamespace(content=blocks, stop_reason="tool_use", usage=usage(**u),
                           model="claude-opus-5-5", stop_details=None)


class _Stream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        for b in self.msg.content:
            yield SimpleNamespace(type="content_block_start", content_block=b)

    def get_final_message(self):
        return self.msg


class FakeMessages:
    def __init__(self, script):
        self.script = script
        self.calls: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def stream(self, **kwargs):
        with self._lock:
            snap = copy.deepcopy(kwargs)
            self.calls.append(snap)
            n = len(self.calls) - 1
        if callable(self.script):
            msg = self.script(snap, n)
        else:
            msg = self.script[min(n, len(self.script) - 1)]
        if isinstance(msg, BaseException):
            raise msg
        return _Stream(msg)

    def create(self, **kwargs):  # used by ClaudeRewriter only
        raise AssertionError("query rewriting must not call the API in these tests")


class FakeAnthropic:
    def __init__(self, script: list | Callable[[dict, int], Any]):
        self.beta = SimpleNamespace(messages=FakeMessages(script))

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.beta.messages.calls


# ------------------------------------------------------------------ pipelines

@pytest.fixture(scope="session")
def store():
    return default_store()


@pytest.fixture(scope="session")
def search():
    return GitaSearch(rewrite=False)


def make_pipeline(client, search=None, rewriter=None, **cfg) -> GitaPipeline:
    config = PipelineConfig(backend="api", **{"timeout_s": 30, **cfg})
    s = search or GitaSearch(rewrite=rewriter is not None)
    backend = ApiBackend(config.model, s, client=client, rewrite=rewriter is not None, rewriter=rewriter)
    return GitaPipeline(config, backend, default_store())


def ask(pipe, question: str, profile: Profile | None = None, history: list[Turn] | None = None):
    return list(pipe.stream(AnswerRequest(question=question, profile=profile or Profile(),
                                          history=history or [])))


def done(events) -> Done:
    last = events[-1]
    assert isinstance(last, Done), last
    return last


# ------------------------------------------------------------------ contract JSON

USAGE = {"questions_today": 1, "daily_limit": 30, "resets_at": "2026-11-02T00:00:00Z"}


def to_contract(events, language: str = "en") -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = [("meta", {"conversation_id": "c_1", "user_message_id": "m_1",
                                             "message_id": "m_2", "language": language})]
    for e in events:
        if isinstance(e, Status):
            out.append(("status", {"stage": e.stage, "detail": e.detail}))
        elif isinstance(e, TextDelta):
            out.append(("text", {"section": e.section, "delta": e.text}))
        elif isinstance(e, VerseCardEvent):
            out.append(("verse", {"card": e.card}))
        elif isinstance(e, Done):
            out.append(("done", {"message_id": "m_2", "text": e.text, "usage": USAGE,
                                 "answer": {"blocks": e.blocks, "cited": e.cited, "language": e.language}}))
        elif isinstance(e, PipelineError):
            out.append(("error", {"code": e.code, "message": e.message}))
        else:  # pragma: no cover
            raise AssertionError(f"unknown event {e!r}")
    return out


def check_contract(events, language: str = "en") -> None:
    """Section 5 order + every payload against the JSON Schema; text deltas rebuild the blocks."""
    check_examples.check_stream(to_contract(events, language))
    last = events[-1]
    if isinstance(last, Done):
        check_examples.validate("Answer", {"blocks": last.blocks, "cited": last.cited, "language": last.language})
        # concatenated deltas per section between cards == the text blocks
        rebuilt: list[dict] = []
        for e in events:
            if isinstance(e, TextDelta):
                if rebuilt and rebuilt[-1].get("type") == "text" and rebuilt[-1]["section"] == e.section:
                    rebuilt[-1]["markdown"] += e.text
                else:
                    rebuilt.append({"type": "text", "section": e.section, "markdown": e.text})
            elif isinstance(e, VerseCardEvent):
                rebuilt.append({"type": "verse", "card": e.card})
        assert rebuilt == last.blocks
        for key in ("language", "seconds", "model", "tokens", "cost_usd", "tool_calls", "tool_rounds",
                    "direct_lookup", "attempts", "redacted"):
            assert key in last.metrics, key
        assert set(last.metrics["tokens"]) == {"input", "output", "cache_read", "cache_creation"}


GOOD = """\
Yes, the Gita speaks to this directly.

**Relevant verses:**

{{verse:2.47}}
Krishna says your part is the work itself, not its results.

**Interpretation (not scripture):** Do the work well and let go of the outcome.
"""


def good_answer(verses=("2.47",), language_heads=("Relevant verses", "Interpretation (not scripture)"),
                summary="Yes, the Gita speaks to this directly.", interp="Do the work well and let go of the outcome.",
                meaning="This verse bears on the question.") -> str:
    vh, ih = language_heads
    body = "\n\n".join(f"{{{{verse:{v}}}}}\n{meaning}" for v in verses)
    return f"{summary}\n\n**{vh}:**\n\n{body}\n\n**{ih}:** {interp}\n"
