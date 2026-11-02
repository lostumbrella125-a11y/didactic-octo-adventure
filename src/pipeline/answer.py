"""Validated placeholder answer -> contract Answer blocks, verse cards, text deltas, plain text.

The agent writes (headings translated per language):

    One or two sentences: does the Gita address this?

    **Relevant verses:**

    {{verse:2.47}}
    One sentence explaining the verse.            <- the card's `meaning`

    **Interpretation (not scripture):** ...

Parsing is lenient: the headings may be bold or not, in the user's language or in English, with or
without a colon, `###`-prefixed; the meaning may sit on the placeholder's own line after a dash,
or on the next line(s) up to a blank line, with list markers or "Meaning:" labels. Anything the
parser can't place is kept as text in section "other" rather than dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from indic_transliteration import sanscript

from render import Renderer, RenderEvent, Verse

from .interface import USER_SCRIPT, TextDelta, VerseCardEvent
from .languages import Lang, all_headings
from .prompts import MEANING_MAX

_V_HEADS, _I_HEADS = all_headings()


def _heading_re(names: list[str], generic: str) -> re.Pattern[str]:
    alts = "|".join(re.escape(n) for n in sorted(set(names), key=len, reverse=True))
    return re.compile(
        r"^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*|__)?[ \t]*(?:" + alts + "|" + generic + r")[ \t]*"
        r"(?:\*\*|__)?[ \t]*[:：]?[ \t]*(?:\*\*|__)?[ \t]*:?[ \t]*",
        re.I | re.M,
    )


VERSES_HEAD = _heading_re(_V_HEADS, r"relevant\s+verses?(?:\s*\([^)\n]*\))?")
INTERP_HEAD = _heading_re(_I_HEADS, r"interpretation(?:\s*\([^)\n]*\))?")
_MEANING_PREFIX = re.compile(
    r"^[\s>*_\-–—•:→↳|]*(?:(?:meaning|explanation|why)[*_\s]*[:：\-][*_\s]*)?", re.I)
_SENTENCE_END = re.compile(r"[.!?।॥](?=\s|$)")


def user_script(verse: Verse, language: str) -> dict[str, str] | None:
    scheme = USER_SCRIPT.get(language)
    if not scheme:
        return None
    return {"script": scheme, "text": sanscript.transliterate(verse.sanskrit, sanscript.DEVANAGARI, scheme)}


def verse_card(verse: Verse, language: str, meaning: str | None) -> dict[str, Any]:
    """CONTRACT section 6. Every field except `meaning` is a stored field or a deterministic
    transliteration of one."""
    return {
        "id": verse.id,
        "chapter": verse.chapter,
        "verse": verse.verse,
        "speaker": verse.speaker,
        "addressee": verse.addressee,
        "sanskrit": verse.sanskrit,
        "iast": verse.transliteration,
        "user_script": user_script(verse, language),
        "translation": verse.translation,
        "translator": verse.translator,
        "meaning": meaning,
        "meaning_language": language if meaning else None,
    }


def clip_meaning(text: str) -> str | None:
    """One line, at most MEANING_MAX characters: cut at a sentence end if possible, else at a word."""
    t = " ".join(text.split())
    t = _MEANING_PREFIX.sub("", t)
    t = re.sub(r"(\*\*|__)", "", t).strip()
    if not t:
        return None
    if len(t) <= MEANING_MAX:
        return t
    head = t[:MEANING_MAX]
    if "“" in head and "”" not in head[head.rindex("“"):]:  # never cut an inline quote
        head = head[:head.rindex("“")].rstrip()
    ends = [m.end() for m in _SENTENCE_END.finditer(head)]
    if ends and ends[-1] >= 40:
        return head[:ends[-1]].strip()
    cut = head[:MEANING_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,;:-–—")
    return (cut + "…") if cut else None


@dataclass
class BuiltAnswer:
    blocks: list[dict[str, Any]] = field(default_factory=list)
    cited: list[str] = field(default_factory=list)
    text: str = ""
    events: list[RenderEvent] = field(default_factory=list)

    def answer(self, language: str) -> dict[str, Any]:
        return {"blocks": self.blocks, "cited": self.cited, "language": language}

    def stream_events(self) -> list[TextDelta | VerseCardEvent]:
        out: list[TextDelta | VerseCardEvent] = []
        for b in self.blocks:
            if b["type"] == "verse":
                out.append(VerseCardEvent(card=b["card"]))
            else:
                out += [TextDelta(section=b["section"], text=piece) for piece in split_deltas(b["markdown"])]
        return out


def split_deltas(markdown: str) -> list[str]:
    """Sentence/phrase-sized pieces whose concatenation is exactly `markdown`."""
    pieces = [m.group(0) for m in re.finditer(r".*?(?:[.!?।॥]+[\s]+|\n\n+|\n|$)", markdown, re.S) if m.group(0)]
    out: list[str] = []
    for p in pieces:  # keep the pieces sentence-sized, but not tiny
        if out and (len(out[-1]) < 20 or not out[-1].strip()):
            out[-1] += p
        else:
            out.append(p)
    assert "".join(out) == markdown
    return out


def _sections(text: str) -> list[tuple[str, str]]:
    """[(section, chunk)] in order; heading lines removed (they are re-added canonically)."""
    v = VERSES_HEAD.search(text)
    i = INTERP_HEAD.search(text, v.end() if v else 0)
    if not v and not i:
        return [("other", text)]
    out: list[tuple[str, str]] = []
    if v:
        out.append(("summary", text[:v.start()]))
        out.append(("verses_heading", ""))
        out.append(("verses", text[v.end():i.start() if i else len(text)]))
    else:
        assert i is not None
        out.append(("summary", text[:i.start()]))
    if i:
        out.append(("interpretation_heading", ""))
        out.append(("interpretation", text[i.end():]))
    return out


class AnswerBuilder:
    def __init__(self, renderer: Renderer):
        self.renderer = renderer

    def build(self, placeholder_answer: str, lang: Lang, language: str, redacted: bool = False) -> BuiltAnswer:
        res = BuiltAnswer()
        items: list[tuple[str, str | dict]] = []  # (section, markdown text | card)
        for section, chunk in _sections(placeholder_answer.replace("\r\n", "\n")):
            if section == "verses_heading":
                items.append(("verses", f"**{lang.verses_heading}:**\n\n"))
                continue
            if section == "interpretation_heading":
                items.append(("interpretation", f"**{lang.interpretation_heading}:**\n\n"))
                continue
            parts, rr = self.renderer.segments(chunk)
            res.events += rr.events
            res.cited += [c for c in rr.cited if c not in res.cited]
            k = 0
            while k < len(parts):
                part = parts[k]
                if isinstance(part, str):
                    items.append((section, part))
                    k += 1
                    continue
                group = []
                while k < len(parts) and not isinstance(parts[k], str):
                    group.append(parts[k])
                    k += 1
                meaning = None
                following = parts[k] if k < len(parts) else None
                if section == "verses" and isinstance(following, str):
                    para, _, rest = following.lstrip(" \t\n").partition("\n\n")
                    if para.strip():
                        meaning = clip_meaning(para)
                        parts[k] = rest
                for j, verse in enumerate(group):
                    assert isinstance(verse, Verse)
                    m = meaning if j == len(group) - 1 else None
                    items.append(("card", verse_card(verse, language, m)))
        if redacted:
            items.append(("other", f"*{lang.redacted_note}*"))
        res.blocks = _blocks(items)
        if not res.blocks:  # never return an empty answer
            res.blocks = [{"type": "text", "section": "other", "markdown": f"*{lang.redacted_note}*\n"}]
        res.text = plain_text(res.blocks, lang)
        return res


def _blocks(items: list[tuple[str, str | dict]]) -> list[dict[str, Any]]:
    merged: list[list] = []
    for section, val in items:
        if section == "card":
            merged.append(["verse", val])
        elif merged and merged[-1][0] == section:
            merged[-1][1] += val
        else:
            merged.append([section, val])
    blocks: list[dict[str, Any]] = []
    for kind, val in merged:
        if kind == "verse":
            blocks.append({"type": "verse", "card": val})
            continue
        md = re.sub(r"[ \t]+\n", "\n", val)
        md = re.sub(r"\n{3,}", "\n\n", md).strip()
        if md:
            blocks.append({"type": "text", "section": kind, "markdown": md + "\n\n"})
    for b in reversed(blocks):  # the last text block ends with a single newline
        if b["type"] == "text":
            if b is blocks[-1]:
                b["markdown"] = b["markdown"].rstrip("\n") + "\n"
            break
    return blocks


_MD = [
    (re.compile(r"^[ \t]*#{1,6}[ \t]*", re.M), ""),
    (re.compile(r"^[ \t]*>[ \t]?", re.M), ""),
    (re.compile(r"^[ \t]*[-*•+][ \t]+", re.M), ""),
    (re.compile(r"(\*\*|__)(.+?)\1", re.S), r"\2"),
    (re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", re.S), r"\1"),
    (re.compile(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", re.S), r"\1"),
    (re.compile(r"[*_`]{2,}"), ""),
]


def strip_markdown(md: str) -> str:
    for rx, rep in _MD:
        md = rx.sub(rep, md)
    return md


def plain_text(blocks: list[dict[str, Any]], lang: Lang) -> str:
    """Read-aloud text: no Markdown symbols, no Sanskrit; a card contributes its id and meaning."""
    paras: list[str] = []
    for b in blocks:
        if b["type"] == "verse":
            c = b["card"]
            paras.append(f"{lang.gita} {c['id']}." + (f" {c['meaning']}" if c["meaning"] else ""))
        else:
            t = strip_markdown(b["markdown"]).strip()
            if t:
                paras.append(t)
    text = "\n\n".join(paras)
    return re.sub(r"\n{3,}", "\n\n", text).strip()
