"""Query understanding: verse references, speaker and chapter mentions.

Pure functions over the query text; nothing here touches the database. `GitaSearch.hybrid_search`
uses them to route references straight to get_verse / get_range and to apply speaker and chapter
filters the question names.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
    "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13,
    "fourteenth": 14, "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18,
    "last": 18, "final": 18,
}
_NUM = r"(\d{1,3}|" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + r")"
_DASH = r"\s*(?:-|–|—|to|through|thru|and|&)\s*"

# Names (lower case) -> speaker as stored in the database.
SPEAKER_ALIASES = {
    "krishna": "Krishna", "krsna": "Krishna", "kṛṣṇa": "Krishna", "the lord": "Krishna",
    "the blessed lord": "Krishna", "bhagavan": "Krishna", "sri bhagavan": "Krishna",
    "arjuna": "Arjuna", "partha": "Arjuna",
    "sanjaya": "Sanjaya", "sanjay": "Sanjaya", "samjaya": "Sanjaya",
    "dhritarashtra": "Dhritarashtra", "dhritarastra": "Dhritarashtra",
    "dhrtarastra": "Dhritarashtra", "dhṛtarāṣṭra": "Dhritarashtra",
}
_SPEAKER_NAMES = "|".join(re.escape(n) for n in sorted(SPEAKER_ALIASES, key=len, reverse=True))
_SPEECH_VERB = (
    r"(?:say|says|said|saying|ask|asks|asked|asking|tell|tells|told|teach|teaches|taught|"
    r"speak|speaks|spoke|reply|replies|replied|answer|answers|answered|describe|describes|"
    r"described|explain|explains|explained|declare|declares|declared|mean|means|want|wants|"
    r"question|questions|questioned|doubt|doubts|raise|raises|raised|reveal|reveals|revealed|"
    r"advise|advises|advised|argue|argues|argued|request|requests|requested|report|reports|"
    r"reported|narrate|narrates|narrated|instruct|instructs|instructed|feel|feels|felt)"
)
# A speaker counts as named only when they are the one speaking, e.g. "what does Arjuna ask",
# "Krishna says", "Arjuna's question", "according to Krishna"; not "a devotee dear to Krishna".
_SPEAKER_PATTERNS = [
    re.compile(rf"\b(?:does|did|do|will|would|can|could)\s+({_SPEAKER_NAMES})\s+{_SPEECH_VERB}\b", re.I),
    re.compile(rf"\b({_SPEAKER_NAMES})\s+{_SPEECH_VERB}\b", re.I),
    re.compile(rf"\b({_SPEAKER_NAMES})(?:'s|’s)\s+(?:words|question|questions|doubt|doubts|"
               rf"speech|reply|answer|advice|teaching|teachings|lament|plea|request|account|"
               rf"report|description)\b", re.I),
    re.compile(rf"\b(?:according to|words of|spoken by|said by|asked by|told by)\s+"
               rf"({_SPEAKER_NAMES})\b", re.I),
]

_GITA_PREFIX = r"(?:(?:bhagavad[\s-]?)?g[iī]t[aā]|bg|bhg)"


@dataclass(frozen=True)
class VerseRef:
    """chapter.start through chapter.end (inclusive); start == end for a single verse."""

    chapter: int
    start: int
    end: int

    @property
    def single(self) -> bool:
        return self.start == self.end

    def __str__(self) -> str:
        if self.single:
            return f"{self.chapter}.{self.start}"
        return f"{self.chapter}.{self.start}-{self.end}"


@dataclass
class ParsedQuery:
    text: str
    refs: list[VerseRef] = field(default_factory=list)
    speaker: str | None = None
    chapter: int | None = None


def _num(token: str) -> int:
    token = token.lower()
    return NUMBER_WORDS[token] if token in NUMBER_WORDS else int(token)


def _verse_list(text: str) -> list[int]:
    """'62 and 63' / '62, 63 and 64' / '62-64' -> [62, 63, 64] style endpoints (start, end)."""
    nums = [int(n) for n in re.findall(r"\d{1,3}", text)]
    if not nums:
        return []
    if re.search(r"(?:-|–|—|\bto\b|\bthrough\b|\bthru\b)", text) and len(nums) == 2:
        return list(range(nums[0], nums[1] + 1)) if nums[0] <= nums[1] else []
    return nums


def _group(chapter: int, verses: list[int]) -> list[VerseRef]:
    """Consecutive verse numbers become one range; others stay separate."""
    out: list[VerseRef] = []
    for v in sorted(set(verses)):
        if out and out[-1].chapter == chapter and v == out[-1].end + 1:
            out[-1] = VerseRef(chapter, out[-1].start, v)
        else:
            out.append(VerseRef(chapter, v, v))
    return out


_VERSES_WORD = r"(?:verses?|vv?\.|shlokas?|slokas?|ślokas?)"
_VERSE_NUMS = r"(\d{1,3}(?:(?:\s*,\s*|\s*(?:-|–|—|to|through|thru|and|&)\s*)\d{1,3})*)"
_CHAPTER_WORD = r"(?:chapter|ch\.?|adhyaya)"

# "chapter 4 verse 7", "chapter 2, verses 62 and 63", "ch. 2 vv. 62-64"
_CH_THEN_V = re.compile(rf"\b{_CHAPTER_WORD}\s*{_NUM}\s*,?\s*{_VERSES_WORD}\s*{_VERSE_NUMS}", re.I)
# "verses 62 and 63 of chapter 2", "verse 7 in chapter four"
_V_THEN_CH = re.compile(rf"\b{_VERSES_WORD}\s*{_VERSE_NUMS}\s*(?:of|in|from)\s+(?:the\s+)?"
                        rf"{_CHAPTER_WORD}\s*{_NUM}\b", re.I)
# "verse 7 of the fourth chapter"
_V_THEN_ORD_CH = re.compile(rf"\b{_VERSES_WORD}\s*{_VERSE_NUMS}\s*(?:of|in|from)\s+(?:the\s+)?"
                            rf"{_NUM}\s+{_CHAPTER_WORD}\b", re.I)
# "2.47", "2:47", "BG 2.22", "Gita 6:5", "2.62-63", "2.62–2.63", "2.62 to 2.64"
_DOTTED = re.compile(
    rf"(?<![\w.:])(?:{_GITA_PREFIX}\s*)?(\d{{1,2}})\s*[.:]\s*(\d{{1,3}})"
    rf"(?:{_DASH}(?:(\d{{1,2}})\s*[.:]\s*)?(\d{{1,3}}))?(?![\w%]|[.:]\d)",
    re.I,
)
# "chapter 3", "in the sixth chapter", "the last chapter"
_CHAPTER_ONLY = re.compile(rf"\b{_CHAPTER_WORD}\s*{_NUM}\b|\b(?:the\s+)?{_NUM}\s+{_CHAPTER_WORD}\b", re.I)


def parse_refs(text: str, max_chapter: int = 18) -> list[VerseRef]:
    """Verse references in `text`, in order of appearance. Chapter numbers outside 1..max_chapter
    and verse 0 are not references (so "version 2.0" or "20.5%" are ignored). Whether the verse
    exists is checked by the caller."""
    found: list[tuple[int, list[VerseRef]]] = []
    taken: list[tuple[int, int]] = []

    def free(m) -> bool:
        return not any(m.start() < e and s < m.end() for s, e in taken)

    def add(m, chapter: int, verses: list[int]) -> None:
        if not 1 <= chapter <= max_chapter or not verses or min(verses) < 1:
            return
        found.append((m.start(), _group(chapter, verses)))
        taken.append((m.start(), m.end()))

    for m in _CH_THEN_V.finditer(text):
        add(m, _num(m.group(1)), _verse_list(m.group(2)))
    for rx in (_V_THEN_CH, _V_THEN_ORD_CH):
        for m in rx.finditer(text):
            if free(m):
                add(m, _num(m.group(2)), _verse_list(m.group(1)))
    for m in _DOTTED.finditer(text):
        if not free(m):
            continue
        ch, v1, ch2, v2 = m.group(1), m.group(2), m.group(3), m.group(4)
        chapter, start = int(ch), int(v1)
        if v2 is None:
            add(m, chapter, [start])
        elif ch2 is not None and int(ch2) != chapter:
            # "2.47 and 3.19": two separate verses in different chapters
            if 1 <= int(ch2) <= max_chapter and int(v2) >= 1:
                found.append((m.start(), [VerseRef(chapter, start, start)]))
                found.append((m.start() + 1, [VerseRef(int(ch2), int(v2), int(v2))]))
                taken.append((m.start(), m.end()))
            else:
                add(m, chapter, [start])
        else:
            end = int(v2)
            joiner = text[m.end(2):m.start(4)]
            if re.search(r"\b(?:and)\b|&", joiner):
                add(m, chapter, [start, end])
            elif end >= start:
                add(m, chapter, list(range(start, end + 1)))
            else:
                add(m, chapter, [start])
    found.sort(key=lambda t: t[0])
    out: list[VerseRef] = []
    for _, refs in found:
        for r in refs:
            if r not in out:
                out.append(r)
    return out


def parse_speaker(text: str) -> str | None:
    """The speaker the question asks about, or None. Only a speaker in a speaking role counts."""
    hits: list[tuple[int, str]] = []
    for rx in _SPEAKER_PATTERNS:
        for m in rx.finditer(text):
            hits.append((m.start(1), SPEAKER_ALIASES[m.group(1).lower()]))
    if not hits:
        return None
    names = {s for _, s in hits}
    if len(names) == 1:
        return names.pop()
    return min(hits)[1]  # several: the first one mentioned in a speaking role


def parse_chapter(text: str, max_chapter: int = 18) -> int | None:
    """A single chapter the question names ("in chapter 3", "the sixth chapter"), or None when it
    names none, several, or one that does not exist."""
    chapters = set()
    for m in _CHAPTER_ONLY.finditer(text):
        token = m.group(1) or m.group(2)
        chapters.add(_num(token))
    if len(chapters) != 1:
        return None
    ch = chapters.pop()
    return ch if 1 <= ch <= max_chapter else None


def parse_query(text: str, max_chapter: int = 18) -> ParsedQuery:
    refs = parse_refs(text, max_chapter)
    return ParsedQuery(
        text=text,
        refs=refs,
        speaker=parse_speaker(text),
        chapter=None if refs else parse_chapter(text, max_chapter),
    )
