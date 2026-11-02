"""Replace verse placeholders with the exact stored text from data/gita.sqlite.

Rules:
- {{verse:X}} / {{verse:X-Y}}: full card(s) built only from stored fields.
- {{quote:X|text}}: rendered inline only if `text` is an exact substring of verse X's stored
  translation. Otherwise the whole {{verse:X}} card is shown instead, and the event is logged.
- An invalid verse id, an invalid range, or a malformed placeholder is removed and logged.
  The renderer never guesses which verse was meant.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from .placeholders import (
    BRACED_RE,
    STRAY_CLOSE_RE,
    UNCLOSED_RE,
    Placeholder,
    parse_body,
)
from .store import Verse, VerseStore, default_store

log = logging.getLogger("gita.render")

_BLOCK = "\x00"  # marks the edges of a card until the final tidy-up


@dataclass(frozen=True)
class RenderEvent:
    kind: str  # quote_mismatch | invalid_id | invalid_range | malformed_placeholder | unclosed_placeholder
    placeholder: str
    detail: str


@dataclass
class RenderResult:
    text: str
    events: list[RenderEvent] = field(default_factory=list)
    cited: list[str] = field(default_factory=list)  # verse ids actually rendered, in order


def _blockquote(text: str) -> list[str]:
    # Markdown hard line break (two trailing spaces) keeps the stored line structure.
    lines = text.split("\n")
    return [f"> {line}  " if i < len(lines) - 1 else f"> {line}" for i, line in enumerate(lines)]


def verse_card(v: Verse) -> str:
    """One full verse card. Every piece of verse text comes straight from the stored record."""
    parts = [f"> **Bhagavad Gita {v.id}** · {v.speaker} to {v.addressee}", ">"]
    parts += _blockquote(v.sanskrit)
    parts.append(">")
    parts += _blockquote(v.transliteration)
    parts.append(">")
    parts += _blockquote(v.translation)
    parts.append(">")
    parts.append(f"> — {v.translator}")
    return "\n".join(parts)


def inline_quote(v: Verse, text: str) -> str:
    return f"“{text}” ({v.id})"


class Renderer:
    def __init__(self, store: VerseStore | None = None):
        self.store = store or default_store()

    def _event(self, result: RenderResult, kind: str, raw: str, detail: str) -> None:
        ev = RenderEvent(kind, raw, detail)
        result.events.append(ev)
        log.warning("%s: %s (%s)", kind, raw, detail)

    def resolve(self, p: Placeholder, result: RenderResult) -> str | list[Verse]:
        """One placeholder -> inline text (a quote, or "" when removed) or the full verses to show
        as cards. Logs render events and records cited ids."""
        if p.kind == "malformed":
            self._event(result, "malformed_placeholder", p.raw, "not a valid {{verse}} or {{quote}}; removed")
            return ""

        if p.kind == "range":
            verses = self.store.range(p.first or "", p.last or "")
            if verses is None:
                self._event(result, "invalid_range", p.raw,
                            "range must be in one chapter, in order, and every verse must exist; removed")
                return ""
            result.cited += [v.id for v in verses]
            return verses

        v = self.store.get_id(p.first or "")
        if v is None:
            self._event(result, "invalid_id", p.raw, f"no verse {(p.first or '').strip()!r} in the database; removed")
            return ""
        result.cited.append(v.id)

        if p.kind == "verse":
            return [v]

        # quote
        if p.text and p.text in v.translation:
            return inline_quote(v, p.text)
        self._event(result, "quote_mismatch", p.raw,
                    f"text is not an exact substring of the stored translation of {v.id}; "
                    f"replaced with the full verse card")
        return [v]

    def _render_one(self, p: Placeholder, result: RenderResult) -> str:
        out = self.resolve(p, result)
        if isinstance(out, str):
            return out
        return _BLOCK + "\n\n".join(verse_card(v) for v in out) + _BLOCK

    def _drop_stray(self, out: str, result: RenderResult) -> str:
        """Remove leftover braces that were never part of a complete placeholder."""
        def drop_unclosed(m: re.Match) -> str:
            self._event(result, "unclosed_placeholder", m.group(0), "opening {{ without closing }}; removed")
            return ""

        out = UNCLOSED_RE.sub(drop_unclosed, out)
        if STRAY_CLOSE_RE.search(out):
            self._event(result, "unclosed_placeholder", "}}", "closing }} without opening {{; removed")
            out = STRAY_CLOSE_RE.sub("", out)
        return out

    def segments(self, text: str) -> tuple[list[str | Verse], RenderResult]:
        """The answer as an ordered list of text pieces (quotes rendered inline) and Verse objects
        (one per card), with the same rules and events as render(). Used to build structured
        answer blocks; `result.text` is left empty."""
        result = RenderResult(text="")
        parts: list[str | Verse] = []
        buf: list[str] = []
        pos = 0
        for m in BRACED_RE.finditer(text):
            buf.append(text[pos:m.start()])
            pos = m.end()
            out = self.resolve(parse_body(m.group(0), m.group(1), m.start(), m.end()), result)
            if isinstance(out, str):
                buf.append(out)
                continue
            parts.append("".join(buf))
            buf = []
            parts.extend(out)
        buf.append(text[pos:])
        parts.append("".join(buf))
        cleaned: list[str | Verse] = []
        for part in parts:
            if isinstance(part, str):
                part = self._drop_stray(part, result)
                if part:
                    cleaned.append(part)
            else:
                cleaned.append(part)
        return cleaned, result

    def render(self, text: str) -> RenderResult:
        result = RenderResult(text="")

        def sub(m: re.Match) -> str:
            p = parse_body(m.group(0), m.group(1), m.start(), m.end())
            return self._render_one(p, result)

        out = BRACED_RE.sub(sub, text.replace(_BLOCK, ""))
        out = self._drop_stray(out, result)

        # Cards are blocks: put each on its own paragraph and tidy the blank lines around it.
        out = re.sub(rf"[ \t]*{_BLOCK}[ \t]*", "\n\n", out)
        out = re.sub(r"\n{3,}", "\n\n", out).strip() + "\n"
        result.text = out
        return result


def render(text: str, store: VerseStore | None = None) -> RenderResult:
    return Renderer(store).render(text)
