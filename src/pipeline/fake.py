"""FakePipeline: a fixed, contract-valid answer with real verse cards, no network (CONTRACT
section 9). For the server's tests and local UI work.

    FakePipeline()                      the standard answer (2.47 and 2.48, in the request language's
                                        headings and verse-card script; English prose)
    FakePipeline(fail_with="timeout")   yields the statuses, then PipelineError(timeout)
    FakePipeline(delay=0.2)             sleeps between events (to exercise streaming)
"""

from __future__ import annotations

import time
from typing import Iterator

from render import Renderer, VerseStore, default_store

from .answer import AnswerBuilder
from .errors import error
from .interface import LANGUAGES, AnswerRequest, Done, ErrorCode, PipelineEvent, Status
from .languages import answer_lang

FAKE_ANSWER = """\
Yes, the Gita addresses this directly: Krishna tells Arjuna to act without being driven by the results.

**Relevant verses:**

{{verse:2.47}}
Krishna says our part is the action itself, not control over its results.

{{verse:2.48}}
He asks for steady action, balanced in success and failure.

**Interpretation (not scripture):** Put your full effort into the work in front of you, and let the \
outcome be what it will be. Judge the day by how well you acted, not by what came of it.
"""


class FakePipeline:
    def __init__(self, store: VerseStore | None = None, delay: float = 0.0,
                 fail_with: ErrorCode | None = None, answer: str = FAKE_ANSWER):
        self.store = store or default_store()
        self.delay = delay
        self.fail_with = fail_with
        self.answer = answer
        self.builder = AnswerBuilder(Renderer(self.store))
        self.requests: list[AnswerRequest] = []

    def _pause(self) -> None:
        if self.delay:
            time.sleep(self.delay)

    def stream(self, request: AnswerRequest) -> Iterator[PipelineEvent]:
        self.requests.append(request)
        t0 = time.monotonic()
        language = request.profile.language if request.profile.language in LANGUAGES else "en"
        for stage, detail in (("understanding", None), ("searching", None), ("reading", "2.47"),
                              ("writing", None), ("checking", None)):
            yield Status(stage=stage, detail=detail)  # type: ignore[arg-type]
            self._pause()
        metrics = {"language": language, "seconds": 0.0, "model": "fake", "backend": "fake",
                   "tokens": {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0},
                   "cost_usd": 0.0, "tool_calls": [], "tool_rounds": 0, "direct_lookup": False,
                   "attempts": 1, "redacted": False}
        if self.fail_with:
            yield error(self.fail_with, "FakePipeline(fail_with=...)", metrics)
            return
        lang = answer_lang("en", request.question)
        lang = type(lang)(**{**lang.__dict__, **_headings(language)})
        built = self.builder.build(self.answer, lang, language)
        for b in built.blocks:  # the canned explanations are English
            if b["type"] == "verse" and b["card"]["meaning"]:
                b["card"]["meaning_language"] = "en"
        for ev in built.stream_events():
            yield ev
            self._pause()
        metrics["seconds"] = round(time.monotonic() - t0, 3)
        metrics["cited"] = built.cited
        yield Done(answer_placeholder=self.answer, blocks=built.blocks, cited=built.cited,
                   text=built.text, language=language, metrics=metrics)


def _headings(language: str) -> dict[str, str]:
    from .languages import LANGS
    lg = LANGS[language]
    return {"verses_heading": lg.verses_heading, "interpretation_heading": lg.interpretation_heading,
            "gita": lg.gita}
