"""The placeholder grammar, shared by the renderer and the validator.

    {{verse:2.47}}                                   one full verse card
    {{verse:2.62-2.63}}                              a range of full cards (same chapter)
    {{quote:16.21|Triple is the gate of this hell}}  short inline quote from the translation
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Anything between double braces. Kind and body are checked afterwards so that a malformed
# placeholder is still recognised as one (and removed) rather than left in the answer.
BRACED_RE = re.compile(r"\{\{([^{}]*)\}\}")
# An opening {{ that is never closed on its line.
UNCLOSED_RE = re.compile(r"\{\{[^{}\n]*(?=\n|$)")
STRAY_CLOSE_RE = re.compile(r"\}\}")

VERSE_BODY_RE = re.compile(r"verse:\s*(\d{1,3}\.\d{1,3})\s*(?:-\s*(\d{1,3}\.\d{1,3})\s*)?", re.S)
QUOTE_BODY_RE = re.compile(r"quote:\s*(\d{1,3}\.\d{1,3})\s*\|(.*)", re.S)


@dataclass(frozen=True)
class Placeholder:
    raw: str
    start: int
    end: int
    kind: str  # "verse", "range", "quote" or "malformed"
    first: str | None = None  # verse id
    last: str | None = None  # range end id
    text: str | None = None  # quote text


def parse_body(raw: str, body: str, start: int, end: int) -> Placeholder:
    m = VERSE_BODY_RE.fullmatch(body)
    if m:
        if m.group(2):
            return Placeholder(raw, start, end, "range", m.group(1), m.group(2))
        return Placeholder(raw, start, end, "verse", m.group(1))
    m = QUOTE_BODY_RE.fullmatch(body)
    if m:
        return Placeholder(raw, start, end, "quote", m.group(1), text=m.group(2))
    return Placeholder(raw, start, end, "malformed")


def find_placeholders(text: str) -> list[Placeholder]:
    """Every {{...}} in the text, in order, including malformed ones."""
    return [parse_body(m.group(0), m.group(1), m.start(), m.end()) for m in BRACED_RE.finditer(text)]


def mask_placeholders(text: str) -> str:
    """The text with every {{...}} blanked out (same length, so offsets still line up)."""
    return BRACED_RE.sub(lambda m: " " * len(m.group(0)), text)
