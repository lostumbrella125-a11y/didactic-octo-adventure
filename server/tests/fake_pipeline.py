"""A contract-valid fake AnswerPipeline for server tests (no network, no model).

Verse cards are built from data/gita.sqlite (stored fields verbatim, opened read-only) plus a deterministic
indic_transliteration of the stored Devanagari for user_script. `meaning` is a fixed placeholder line.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from indic_transliteration import sanscript

from pipeline.interface import (
    USER_SCRIPT,
    AnswerRequest,
    Done,
    PipelineError,
    PipelineEvent,
    Status,
    TextDelta,
    VerseCardEvent,
)

REPO = Path(__file__).resolve().parents[2]
GITA_DB = REPO / "data" / "gita.sqlite"

_SCHEMES = {"tamil": sanscript.TAMIL, "telugu": sanscript.TELUGU, "kannada": sanscript.KANNADA,
            "malayalam": sanscript.MALAYALAM, "bengali": sanscript.BENGALI, "gujarati": sanscript.GUJARATI}


def verse_card(verse_id: str, language: str, meaning: str | None = "Explanation placeholder line.",
               db_path: Path = GITA_DB) -> dict[str, Any]:
    conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM verses WHERE id = ?", (verse_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise KeyError(verse_id)
    scheme = USER_SCRIPT.get(language)
    user_script = None
    if scheme:
        user_script = {"script": scheme,
                       "text": sanscript.transliterate(row["sanskrit"], sanscript.DEVANAGARI, _SCHEMES[scheme])}
    return {
        "id": row["id"], "chapter": row["chapter"], "verse": row["verse"],
        "speaker": row["speaker"], "addressee": row["addressee"],
        "sanskrit": row["sanskrit"], "iast": row["transliteration"],
        "user_script": user_script,
        "translation": row["translation"], "translator": row["translator"],
        "meaning": meaning, "meaning_language": language if meaning is not None else None,
    }


METRICS = {"seconds": 0.01, "model": "fake-model",
           "tokens": {"input": 100, "output": 50, "cache_read": 10, "cache_creation": 5},
           "cost_usd": 0.0012, "tool_calls": ["keyword_search", "get_verse"], "tool_rounds": 2,
           "direct_lookup": False, "attempts": 1, "redacted": False}

SECRET = "SECRET-INTERNAL-DETAIL /etc/passwd sk-ant-xyz"


class FakePipeline:
    """Modes (attribute `mode`, may be changed between requests):
    ok        Status*, text/verse deltas, Done
    error     Status, then PipelineError(code=self.error_code, internal=SECRET)
    raise     Status, then raises RuntimeError(SECRET)
    raise_now raises before yielding anything
    slow      sleeps `delay` seconds before answering (for timeout / ping tests)
    block     waits on `release` (threading.Event) before answering
    no_done   yields deltas and ends without Done
    """

    def __init__(self, mode: str = "ok", verse_id: str = "2.47") -> None:
        self.mode = mode
        self.verse_id = verse_id
        self.error_code = "pipeline_failed"
        self.delay = 0.0
        self.release = threading.Event()
        self.requests: list[AnswerRequest] = []
        self._lock = threading.Lock()
        self.counter = 0

    def answer_parts(self, request: AnswerRequest, n: int) -> tuple[list[PipelineEvent], Done]:
        lang = request.profile.language
        card = verse_card(self.verse_id, lang)
        summary = [f"Yes, the Gita addresses this (answer {n}). ", "It speaks of action without attachment.\n\n"]
        verses = ["**Relevant verses:**\n\n"]
        interp = ["**Interpretation (not scripture):**\n\n", "Do your best work; ", "let go of the outcome.\n"]
        events: list[PipelineEvent] = [TextDelta("summary", s) for s in summary]
        events += [TextDelta("verses", s) for s in verses]
        events.append(VerseCardEvent(card))
        events += [TextDelta("interpretation", s) for s in interp]
        blocks = [{"type": "text", "section": "summary", "markdown": "".join(summary)},
                  {"type": "text", "section": "verses", "markdown": "".join(verses)},
                  {"type": "verse", "card": card},
                  {"type": "text", "section": "interpretation", "markdown": "".join(interp)}]
        placeholder = (f"Yes, the Gita addresses this (answer {n}).\n\n**Relevant verses:**\n\n"
                       f"{{{{verse:{self.verse_id}}}}}\n\n**Interpretation (not scripture):**\n\nDo your best work.")
        text = (f"Yes, the Gita addresses this (answer {n}). It speaks of action without attachment. "
                f"Relevant verses: {self.verse_id}. {card['meaning']} Interpretation (not scripture): "
                "Do your best work; let go of the outcome.")
        done = Done(answer_placeholder=placeholder, blocks=blocks, cited=[self.verse_id], text=text,
                    language=lang, metrics={**METRICS, "language": lang})
        return events, done

    def stream(self, request: AnswerRequest) -> Iterator[PipelineEvent]:
        with self._lock:
            self.requests.append(request)
            self.counter += 1
            n = self.counter
        mode = self.mode
        if mode == "raise_now":
            raise RuntimeError(SECRET)
        yield Status("searching")
        if mode == "error":
            yield PipelineError(self.error_code, "Pipeline says: " + SECRET, internal=SECRET,
                                metrics={"model": "fake-model"})
            return
        if mode == "raise":
            raise RuntimeError(SECRET)
        if mode == "slow":
            time.sleep(self.delay)
        if mode == "block":
            self.release.wait(30)
        yield Status("reading", self.verse_id)
        yield Status("writing")
        yield Status("checking")
        events, done = self.answer_parts(request, n)
        yield from events
        if mode == "no_done":
            return
        yield done
