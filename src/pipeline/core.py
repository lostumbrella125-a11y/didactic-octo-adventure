"""GitaPipeline: AnswerRequest -> Status events -> validated, rendered answer events -> Done.

    understanding  (yielded at once, before any model call)
    searching / reading <id> / writing      (from the backend while the agent works)
    checking       (validator; one retry with the problems; redaction if still invalid)
    TextDelta / VerseCardEvent ...          (only after validation and rendering)
    Done | PipelineError                    (exactly one, last)

The work runs in a worker thread per request; the generator waits on a queue with the request's
deadline (PIPELINE_TIMEOUT_S), so a hung model call ends in PipelineError("timeout") on time.
stream() never raises: every failure becomes a PipelineError with a user-safe message.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Iterator

from render import Renderer, VerseStore
from validator import Validator, feedback, redact
from validator.checks import SILENT_CODES

from .answer import VERSES_HEAD, AnswerBuilder
from .backend import Backend, Cancelled, RequestContext
from .config import PipelineConfig
from .direct import detect, placeholders_for, verses_for
from .errors import error, to_error
from .interface import LANGUAGES, AnswerRequest, Done, PipelineError, PipelineEvent, Status
from .languages import Lang, answer_lang
from .prompts import direct_lookup_prompt, request_block, rewrite_context
from .usage import Usage

log = logging.getLogger("gita.pipeline")


@dataclass
class _Final:
    events: list[PipelineEvent]


class GitaPipeline:
    def __init__(self, config: PipelineConfig, backend: Backend, store: VerseStore):
        self.config = config
        self.backend = backend
        self.store = store
        self.validator = Validator(store)
        self.renderer = Renderer(store)
        self.builder = AnswerBuilder(self.renderer)
        # build the multi-script Sanskrit index (a few seconds) before the first answer needs it
        threading.Thread(target=lambda: self.validator.sanskrit, name="gita-sanskrit-index", daemon=True).start()

    # ------------------------------------------------------------------ public

    def ready(self) -> bool:
        """True when the backend is configured (API key / CLI present). Cheap, no network."""
        check = getattr(self.backend, "ready", None)
        return bool(check()) if callable(check) else True

    def stream(self, request: AnswerRequest) -> Iterator[PipelineEvent]:
        t0 = time.monotonic()
        deadline = t0 + float(self.config.timeout_s)
        q: queue.Queue[Any] = queue.Queue()
        cancel = threading.Event()
        rid = request.request_id or uuid.uuid4().hex[:12]
        base_metrics = {"language": getattr(request.profile, "language", None), "request_id": rid,
                        "backend": self.backend.name, "model": self.backend.model}
        try:
            yield Status(stage="understanding")
            worker = threading.Thread(target=self._work, args=(request, q, cancel, deadline, t0, rid),
                                      name=f"gita-pipeline-{rid}", daemon=True)
            worker.start()
            while True:
                remaining = deadline - time.monotonic()
                try:
                    item = q.get(timeout=max(0.0, remaining))
                except queue.Empty:
                    cancel.set()
                    m = {**base_metrics, "seconds": round(time.monotonic() - t0, 2)}
                    log.warning("request %s: no answer within %ss", rid, self.config.timeout_s)
                    yield error("timeout", f"no final answer within {self.config.timeout_s}s", m)
                    return
                if isinstance(item, _Final):
                    yield from item.events
                    return
                yield item
        except GeneratorExit:
            cancel.set()
            raise
        except Exception as e:  # noqa: BLE001 - stream() must never raise
            cancel.set()
            log.exception("request %s: pipeline bug", rid)
            yield to_error(e, {**base_metrics, "seconds": round(time.monotonic() - t0, 2)})
        finally:
            cancel.set()

    # ------------------------------------------------------------------ worker

    def _work(self, request: AnswerRequest, q: queue.Queue, cancel: threading.Event, deadline: float,
              t0: float, rid: str) -> None:
        usage = Usage()
        ctx: RequestContext | None = None
        language = getattr(request.profile, "language", "en") or "en"
        try:
            if language not in LANGUAGES:
                language = "en"
            question = (request.question or "").strip()
            if not question:
                q.put(_Final([error("pipeline_failed", "empty question",
                                    {"language": language, "request_id": rid})]))
                return
            history = list(request.history or [])[-self.config.history_turns:]
            lang = answer_lang(language, question)
            ctx = RequestContext(
                question=question, history=history, lang=lang,
                system_request=request_block(lang, request.profile),
                emit=lambda s: None if cancel.is_set() else q.put(s),
                usage=usage, deadline=deadline, cancelled=cancel.is_set,
                rewrite_context=rewrite_context(history, question),
            )
            events = self._answer(ctx, language, lang, t0, rid)
            q.put(_Final(events))
        except Cancelled:
            q.put(_Final([error("timeout", "cancelled or out of time", self._metrics(ctx, usage, language, t0, rid))]))
        except Exception as e:  # noqa: BLE001 - mapped to a user-safe PipelineError
            log.warning("request %s failed: %s: %s", rid, type(e).__name__, e)
            q.put(_Final([to_error(e, self._metrics(ctx, usage, language, t0, rid))]))

    def _answer(self, ctx: RequestContext, language: str, lang: Lang, t0: float, rid: str) -> list[PipelineEvent]:
        session = self.backend.session(ctx)
        refs = detect(ctx.question, self.store)
        direct = refs is not None
        placeholders: list[str] = []
        if refs is not None:
            verses = verses_for(refs, self.store)
            placeholders = placeholders_for(refs)
            ctx.emit(Status(stage="reading", detail=", ".join(str(r) for r in refs)))
            raw = session.direct(direct_lookup_prompt(ctx.question, verses, placeholders))
        else:
            raw = session.answer()
        attempts = [raw]
        error_codes: list[list[str]] = []
        ctx.emit(Status(stage="checking"))
        markers = (lang.interpretation_heading,)
        check = self.validator.validate(raw, language=language, structure_markers=markers)
        error_codes.append([i.code for i in check.errors])
        for _ in range(self.config.retries):
            if check.ok:
                break
            raw = session.retry(feedback(check), raw)
            attempts.append(raw)
            ctx.emit(Status(stage="checking"))
            check = self.validator.validate(raw, language=language, structure_markers=markers)
            error_codes.append([i.code for i in check.errors])
        redacted = False
        if not check.ok:
            raw = redact(raw, check)
            redacted = any(i.code not in SILENT_CODES for i in check.errors)
            log.warning("request %s: answer still invalid after %d attempt(s); offending text removed",
                        rid, len(attempts))
        if direct:
            raw = _ensure_placeholders(raw, placeholders, lang, self.renderer)
        built = self.builder.build(raw, lang, language, redacted=redacted)
        metrics = self._metrics(ctx, ctx.usage, language, t0, rid)
        metrics.update({
            "direct_lookup": direct, "attempts": len(attempts), "redacted": redacted,
            "validator_errors": error_codes, "render_events": [e.kind for e in built.events],
            "cited": built.cited, "answer_script": "hinglish" if lang.native_name == "Hinglish" else language,
        })
        log.info("request %s: %s, %d attempt(s), %d tool call(s) in %d round(s), %.1fs, $%.4f",
                 rid, "direct lookup" if direct else "agent", len(attempts), len(ctx.tool_calls),
                 ctx.tool_rounds, metrics["seconds"], metrics["cost_usd"])
        done = Done(answer_placeholder=raw, blocks=built.blocks, cited=built.cited, text=built.text,
                    language=language, metrics=metrics)
        return [*built.stream_events(), done]

    def _metrics(self, ctx: RequestContext | None, usage: Usage, language: str, t0: float, rid: str) -> dict:
        m: dict[str, Any] = {
            "language": language,
            "request_id": rid,
            "backend": self.backend.name,
            "model": (ctx.model if ctx and ctx.model else self.backend.model),
            "seconds": round(time.monotonic() - t0, 2),
            "tool_calls": list(ctx.tool_calls) if ctx else [],
            "tool_rounds": ctx.tool_rounds if ctx else 0,
            "forced_final_answer": bool(ctx and ctx.forced_final_answer),
            "direct_lookup": False,
            "attempts": 0,
            "redacted": False,
        }
        m.update(usage.metrics())
        return m


def _ensure_placeholders(raw: str, placeholders: list[str], lang: Lang, renderer: Renderer) -> str:
    """Direct lookup: every requested verse is shown, even if the model left a placeholder out."""
    _, rr = renderer.segments(raw)
    cited = set(rr.cited)
    missing = []
    for ph in placeholders:
        _, r = renderer.segments(ph)
        if not set(r.cited) <= cited:
            missing.append(ph)
    if not missing:
        return raw
    block = "\n\n" + "\n\n".join(missing) + "\n\n"
    m = VERSES_HEAD.search(raw)
    if m:
        return raw[:m.end()] + block + raw[m.end():].lstrip("\n")
    return raw.rstrip() + f"\n\n**{lang.verses_heading}:**" + block


def make_backend(config: PipelineConfig, store: VerseStore) -> Backend:
    if config.backend == "cli":
        from .cli_backend import CliBackend
        return CliBackend(config.model, config.db_path, claude_bin=config.claude_bin, rewrite=config.rewrite,
                          rewrite_model=config.rewrite_model, direct_model=config.direct_model)
    if config.backend == "api":
        from gita_search import GitaSearch

        from .api_backend import ApiBackend
        search = GitaSearch(config.db_path, rewrite=config.rewrite)
        return ApiBackend(config.model, search, effort=config.effort, direct_effort=config.direct_effort,
                          max_tokens=config.max_tokens, rewrite_model=config.rewrite_model,
                          direct_model=config.direct_model)
    raise ValueError(f"unknown GITA_AGENT_BACKEND {config.backend!r} (expected api or cli)")


def is_error(ev: PipelineEvent) -> bool:
    return isinstance(ev, PipelineError)
