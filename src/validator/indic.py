"""Sanskrit verse text in Indic scripts: detection by n-gram overlap with the stored verses.

Hindi and Marathi answers are written in Devanagari, and Tamil, Telugu, Kannada, Malayalam,
Bengali and Gujarati answers in their own scripts, so "any Devanagari is an error" no longer works
for every language. Instead, the stored Sanskrit of every verse is indexed in Devanagari and in
its deterministic transliteration into each Indic script (indic_transliteration.sanscript), and
a run of answer words that matches the stored verse words is flagged, whatever script it is in.

Matching:
- Each answer word is a maximal run of letters of one Indic script (dandas, digits and the
  avagraha split words, the same way on both sides).
- Devanagari words are compared strictly (diacritics folded only).
- Words in other scripts are converted back to Latin with sanscript and compared loosely (no
  aspiration, voiced = voiceless, doubled letters collapsed), because e.g. Tamil script cannot
  tell ka/kha/ga/gha apart and the model may spell a word differently from sanscript.
- A match is a run of 3 consecutive stored words (at least MIN_LETTERS[3] letters), 2 words (at
  least MIN_LETTERS[2]) or one long stored word (at least MIN_LETTERS[1], i.e. a whole compound
  like karmaṇy-evādhikāras-te). Ordinary Hindi/Marathi/Tamil prose almost never reproduces such
  runs; verse text always does.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from indic_transliteration import sanscript

# Unicode blocks of the Indic scripts -> sanscript scheme.
BLOCKS: tuple[tuple[int, int, str], ...] = (
    (0x0900, 0x097F, sanscript.DEVANAGARI),
    (0x0980, 0x09FF, sanscript.BENGALI),
    (0x0A00, 0x0A7F, sanscript.GURMUKHI),
    (0x0A80, 0x0AFF, sanscript.GUJARATI),
    (0x0B00, 0x0B7F, sanscript.ORIYA),
    (0x0B80, 0x0BFF, sanscript.TAMIL),
    (0x0C00, 0x0C7F, sanscript.TELUGU),
    (0x0C80, 0x0CFF, sanscript.KANNADA),
    (0x0D00, 0x0D7F, sanscript.MALAYALAM),
)
# Scripts the stored Sanskrit is transliterated into for the index (CONTRACT section 2).
INDEX_SCRIPTS = (sanscript.TAMIL, sanscript.TELUGU, sanscript.KANNADA, sanscript.MALAYALAM,
                 sanscript.BENGALI, sanscript.GUJARATI)
SCRIPT_NAMES = {
    sanscript.DEVANAGARI: "Devanagari", sanscript.BENGALI: "Bengali", sanscript.GURMUKHI: "Gurmukhi",
    sanscript.GUJARATI: "Gujarati", sanscript.ORIYA: "Odia", sanscript.TAMIL: "Tamil",
    sanscript.TELUGU: "Telugu", sanscript.KANNADA: "Kannada", sanscript.MALAYALAM: "Malayalam",
}
MIN_LETTERS = {3: 9, 2: 12, 1: 14}
# Word splits differ (the stored text writes sandhi compounds as one word: "sarvadharmānparityajya";
# a model may write "sarva dharmān parityajya"), so runs of words are also compared as one
# continuous loose letter string: CHAR_GRAM consecutive letters shared with a verse are flagged.
CHAR_GRAM = 16
_ZW = "‌‍"


def _scheme(ch: str) -> str | None:
    o = ord(ch)
    for lo, hi, scheme in BLOCKS:
        if lo <= o <= hi:
            return scheme
    return None


def _is_word_char(ch: str) -> bool:
    if ch in _ZW:
        return True
    cat = unicodedata.category(ch)
    if ch == "ऽ" or ch == "ઽ" or ch == "ঽ" or ch == "ఽ" or ch == "ಽ" or ch == "ഽ":
        return False  # avagraha: splits words, like a space
    return cat[0] in ("L", "M")


@dataclass(frozen=True)
class IndicToken:
    text: str
    scheme: str
    start: int
    end: int


def indic_tokens(text: str) -> list[IndicToken]:
    """Maximal runs of letters/marks of one Indic script."""
    out: list[IndicToken] = []
    i, n = 0, len(text)
    while i < n:
        sch = _scheme(text[i])
        if sch is None or not _is_word_char(text[i]) or text[i] in _ZW:
            i += 1
            continue
        j = i + 1
        while j < n and _is_word_char(text[j]) and (text[j] in _ZW or _scheme(text[j]) == sch):
            j += 1
        tok = text[i:j]
        out.append(IndicToken(tok, sch, i, j))
        i = j
    return out


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if c.isalpha() and not unicodedata.combining(c)).lower()


_ASPIRATE = re.compile(r"([kgcjtdpb])h")
_VOICED = str.maketrans({"g": "k", "j": "c", "d": "t", "b": "p", "w": "v", "z": "s", "f": "p"})
_DOUBLE = re.compile(r"(.)\1+")


def _loose(folded: str) -> str:
    s = folded.replace("sh", "s")
    s = _ASPIRATE.sub(r"\1", s)
    s = s.translate(_VOICED)
    return _DOUBLE.sub(r"\1", s)


@lru_cache(maxsize=50000)
def token_key(token: str, scheme: str) -> str:
    """Comparison key of one word: strict for Devanagari, loose for other scripts."""
    token = token.replace("‌", "").replace("‍", "")
    latin = _fold(sanscript.transliterate(token, scheme, sanscript.IAST))
    return latin if scheme == sanscript.DEVANAGARI else _loose(latin)


class SanskritIndex:
    """n-gram tables of the stored Sanskrit: strict (Devanagari) and loose (all scripts)."""

    def __init__(self, verses: list) -> None:
        self.strict: dict[int, dict[tuple[str, ...], set[str]]] = {1: {}, 2: {}, 3: {}}
        self.loose: dict[int, dict[tuple[str, ...], set[str]]] = {1: {}, 2: {}, 3: {}}
        self.chargrams: dict[int, str] = {}  # hash of a loose letter k-gram -> a verse id
        for v in verses:
            self._add(self.strict, [token_key(t.text, t.scheme) for t in indic_tokens(v.sanskrit)], v.id)
            variants = [v.sanskrit] + [sanscript.transliterate(v.sanskrit, sanscript.DEVANAGARI, s)
                                       for s in INDEX_SCRIPTS]
            for text in variants:
                keys = []
                for t in indic_tokens(text):
                    k = token_key(t.text, t.scheme)
                    keys.append(_loose(k) if t.scheme == sanscript.DEVANAGARI else k)
                self._add(self.loose, keys, v.id)
                joined = "".join(keys)
                for i in range(len(joined) - CHAR_GRAM + 1):
                    self.chargrams.setdefault(hash(joined[i:i + CHAR_GRAM]), v.id)

    @staticmethod
    def _add(tables, keys: list[str], vid: str) -> None:
        for n, table in tables.items():
            for i in range(len(keys) - n + 1):
                g = tuple(keys[i:i + n])
                if all(g) and sum(map(len, g)) >= MIN_LETTERS[n]:
                    table.setdefault(g, set()).add(vid)

    def find(self, text: str) -> list[tuple[int, int, str, Counter]]:
        """[(start, end, scheme, verse-id counts)] for runs of Sanskrit verse words in `text`."""
        toks = indic_tokens(text)
        keys = [token_key(t.text, t.scheme) for t in toks]
        runs: list[list] = []  # [first_tok, end_tok, Counter]
        for i, t in enumerate(toks):
            for n in (3, 2, 1):
                if i + n > len(toks) or not _phrase(text, toks, i, i + n - 1):
                    continue
                gram = tuple(keys[i:i + n])
                table = self.strict[n] if t.scheme == sanscript.DEVANAGARI else self.loose[n]
                ids = table.get(gram)
                if ids:
                    runs.append([i, i + n, Counter(ids)])
                    break
        runs += self._char_runs(text, toks, keys)
        runs.sort(key=lambda r: (r[0], r[1]))
        merged: list[list] = []
        for a, b, c in runs:
            if merged and a <= merged[-1][1] and _phrase(text, toks, merged[-1][0], a):
                merged[-1][1] = max(merged[-1][1], b)
                merged[-1][2].update(c)
            else:
                merged.append([a, b, Counter(c)])
        return [(toks[a].start, toks[b - 1].end, toks[a].scheme, c) for a, b, c in merged]

    def _char_runs(self, text: str, toks: list[IndicToken], keys: list[str]) -> list[list]:
        """Token runs whose concatenated loose letters share CHAR_GRAM letters with a verse."""
        out: list[list] = []
        i = 0
        while i < len(toks):
            j = i  # one phrase: consecutive same-script tokens
            while j + 1 < len(toks) and _phrase(text, toks, j, j + 1):
                j += 1
            joined, owner = "", []
            for t in range(i, j + 1):
                k = _loose(keys[t]) if toks[t].scheme == sanscript.DEVANAGARI else keys[t]
                joined += k
                owner += [t] * len(k)
            for pos in range(len(joined) - CHAR_GRAM + 1):
                vid = self.chargrams.get(hash(joined[pos:pos + CHAR_GRAM]))
                if vid is None:
                    continue
                a, b = owner[pos], owner[pos + CHAR_GRAM - 1] + 1
                if out and a <= out[-1][1]:
                    out[-1][1] = max(out[-1][1], b)
                    out[-1][2][vid] += 1
                else:
                    out.append([a, b, Counter({vid: 1})])
            i = j + 1
        return out


def _phrase(text: str, toks: list[IndicToken], i: int, j: int) -> bool:
    """Tokens i..j form one phrase: same script, and only spaces/punctuation between them (no
    paragraph break, no letters of another script)."""
    for k in range(i, j):
        if toks[k + 1].scheme != toks[i].scheme:
            return False
        gap = text[toks[k].end:toks[k + 1].start]
        if "\n\n" in gap or any(ch.isalpha() for ch in gap):
            return False
    return True


_indexes: dict[str, SanskritIndex] = {}
_lock = threading.Lock()


def sanskrit_index(store) -> SanskritIndex:
    key = str(store.db_path)
    with _lock:
        if key not in _indexes:
            _indexes[key] = SanskritIndex(store.all())
        return _indexes[key]
