"""Reject or flag verse text that appears outside placeholders.

The only verse text allowed in an answer is what the renderer puts there from the database. So
before rendering, everything outside {{verse}} / {{quote}} placeholders is checked for:

- devanagari         any Devanagari script (not for Hindi/Marathi answers, whose prose is
                     Devanagari; for those the sanskrit_script check below applies)  (error)
- sanskrit_script    Sanskrit verse words in any Indic script (Devanagari, Tamil, Telugu,
                     Kannada, Malayalam, Bengali, Gujarati...): n-gram overlap with the stored
                     Sanskrit and its deterministic transliterations, see validator/indic.py
                                                                                   (error)
- iast               words with IAST diacritics (ā ī ū ṛ ṅ ñ ṭ ḍ ṇ ś ṣ ṃ ḥ ...)     (error)
- ascii_sanskrit     3+ consecutive words of a stored transliteration typed without
                     diacritics, e.g. "tatha sarirani vihaya"                       (error)
- besant_quote       a quoted span ("…", “…”, ‘…’, «…») sharing 3+ consecutive words
                     with a stored translation, exact or not                        (error)
- scripture_quote    a quoted span in archaic scriptural English (thee, thou, -eth)
                     that does not match any verse                                  (error)
- besant_wording     6+ consecutive words of a stored translation, even unquoted    (error)
- data_issue         the answer talks about typos, misprints or other problems in the
                     stored text / database ("the stored transliteration may contain a
                     typo"). The agent reports those with the report_data_issue tool
                     instead; on redaction the whole sentence is removed            (error)
- placeholder        malformed placeholder or unknown verse id                      (warning)
- structure          no "Interpretation" section marker                             (warning)

Errors make the answer invalid. Warnings are reported but do not block it.

`language` (a CONTRACT section 2 code, default "en") makes the checks language-aware: Hindi and
Marathi prose in Devanagari is allowed, Sanskrit verse text in any script never is. Every check on
Latin text (IAST, ASCII Sanskrit, Besant wording and quotes, data-issue talk) runs unchanged for
every language.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from render.placeholders import UNCLOSED_RE, find_placeholders, mask_placeholders
from render.store import VerseStore, default_store

from .indic import SCRIPT_NAMES, sanskrit_index

# Languages whose prose is written in Devanagari (CONTRACT section 2).
DEVANAGARI_PROSE = frozenset({"hi", "mr"})

QUOTE_NGRAM = 3
UNQUOTED_NGRAM = 6
TRANSLIT_NGRAM = 3
TRANSLIT_MIN_LETTERS = 10  # a matching 3-word Sanskrit run must have at least this many letters
# An English n-gram only counts as Besant's wording if it has enough content words (not just
# "of the", "and that is the").
MIN_CONTENT = {QUOTE_NGRAM: 1, UNQUOTED_NGRAM: 2}
# A quoted span is flagged when matching 3-grams cover at least this share of its words, so one
# everyday phrase ("in front of") inside a longer quote doesn't trip it.
QUOTE_COVERAGE = 0.5
STOPWORDS = frozenset("""
a about above after again against all also am an and any are as at be because been before being
below between both but by can could did do does doing down during each even ever every few for from
further had has have having he her here hers herself him himself his how i if in into is it its
itself just like may me might more most much must my myself no nor not now of off on once one only or
other our ours ourselves out over own same say says said she should so some such than that the their
theirs them themselves then there these they this those through to too under until up upon us very
was we were what when where which while who whom why will with would yet you your yours yourself
yourselves o thee thou thy thine ye unto hath doth shall shalt art
""".split())

DEVANAGARI = "ऀ-ॿ꣠-ꣿ᳐-᳿"
DEVANAGARI_RE = re.compile(f"[{DEVANAGARI}]+(?:[\\s|।॥'’]*[{DEVANAGARI}]+)*")
# Letters that occur in IAST but not in English spelling.
IAST_CHARS = "āīūṛṝḷḹṅñṭḍṇśṣṃṁḥĀĪŪṚṜḶḸṄÑṬḌṆŚṢṂṀḤ"
IAST_RE = re.compile(f"[{IAST_CHARS}]")
WORD_RE = re.compile(r"[^\W\d_]+")
QUOTE_RES = [
    re.compile(r"“([^”\n]{1,1000}?)”"),
    re.compile(r'"([^"\n]{1,1000}?)"'),
    re.compile(r"‘([^’\n]{1,1000}?)’(?![a-z])"),
    re.compile(r"«([^»\n]{1,1000}?)»"),
]
ARCHAIC_RE = re.compile(
    r"\b(thee|thou|thy|thine|ye|hath|doth|shalt|wilt|hast|dost|unto|verily|"
    r"[a-z]{2,}eth|[a-z]{3,}est)\b",
    re.I,
)
# Words ending in -est that are ordinary modern English.
ARCHAIC_EXCEPTIONS = {"best", "rest", "test", "interest", "honest", "modest", "suggest", "request",
                      "highest", "greatest", "latest", "west", "east", "guest", "forest", "invest",
                      "harvest", "protest", "contest", "manifest", "quest", "nest", "chest", "lest",
                      "earnest", "biggest", "closest", "hardest", "smallest", "largest", "strongest",
                      "deepest", "easiest", "simplest", "fullest", "truest", "purest", "oldest",
                      "longest", "worst", "least", "digest", "arrest", "detest", "attest",
                      "something", "nothing", "teeth", "seeth", "beneath", "breath", "death", "faith",
                      "health", "wealth", "both"}
INTERPRETATION_RE = re.compile(r"interpretation", re.I)
# Talk about problems in the stored data. Users never see this; the agent calls report_data_issue.
_FIELD = r"(?:transliteration|translation|devanagari|sanskrit|iast|text|wording|spelling|record|entry|field|data|database|version)"
DATA_ISSUE_RE = re.compile(
    r"\b(?:typos?|typographical|misprint(?:s|ed)?|misspell(?:ed|ing|ings|s)?|mis-?transcri\w*|"
    r"transcription (?:error|mistake)s?|scanning (?:error|mistake)s?|OCR (?:error|mistake)s?)\b"
    r"|\bstored (?:verse |sanskrit |english )?" + _FIELD + r"s?\b"
    r"|\b(?:as|is|are|was|were) stored\b"
    r"|\b(?:the|our|this|my) (?:verse )?(?:database|data ?set)\b|\b(?:our|my) (?:data|records)\b"
    r"|\b" + _FIELD + r"s? (?:here |shown |above |below )?(?:(?:may|might|seems? to|appears? to|does) )?"
    r"(?:contains?|has|have|shows?|includes?)? ?(?:an? |some )?(?:small |minor |apparent |possible )?"
    r"(?:errors?|mistakes?|inconsistenc(?:y|ies)|discrepanc(?:y|ies)|mismatch(?:es)?)\b"
    r"|\b(?:transliteration|translation|devanagari|sanskrit)s? (?:does not|doesn't|do not|don't) match\b",
    re.I,
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n")


def _sentence_span(text: str, a: int, b: int) -> tuple[int, int]:
    """The sentence (or line) around text[a:b], with trailing space, so it can be removed whole."""
    start = 0
    for m in _SENTENCE_END.finditer(text, 0, a):
        start = m.end()
    after = _SENTENCE_END.search(text, b)
    end = after.end() if after else len(text)
    if after and text[after.start():after.end()].endswith("\n"):
        end = after.start()  # keep the line break
    return start, end
REDACTION = "[removed: unverified verse text]"


def fold(s: str) -> str:
    """Lowercase and strip diacritics: 'Śarīrāṇi' -> 'sarirani'."""
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


@dataclass(frozen=True)
class Token:
    text: str
    folded: str
    start: int
    end: int


def tokens(text: str) -> list[Token]:
    return [Token(m.group(0), fold(m.group(0)), m.start(), m.end()) for m in WORD_RE.finditer(text)]


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # "error" | "warning"
    start: int
    end: int
    excerpt: str
    message: str
    verse_ids: tuple[str, ...] = ()


@dataclass
class ValidationResult:
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors


class _Index:
    """n-gram index of the stored translations and transliterations (folded)."""

    def __init__(self, store: VerseStore):
        self.translation: dict[int, dict[tuple[str, ...], set[str]]] = {QUOTE_NGRAM: {}, UNQUOTED_NGRAM: {}}
        self.translit: dict[tuple[str, ...], set[str]] = {}
        for v in store.all():
            words = [t.folded for t in tokens(v.translation)]
            for n in self.translation:
                for i in range(len(words) - n + 1):
                    g = tuple(words[i:i + n])
                    if sum(w not in STOPWORDS for w in g) >= MIN_CONTENT[n]:
                        self.translation[n].setdefault(g, set()).add(v.id)
            words = [t.folded for t in tokens(v.transliteration)]
            for i in range(len(words) - TRANSLIT_NGRAM + 1):
                g = tuple(words[i:i + TRANSLIT_NGRAM])
                if sum(map(len, g)) >= TRANSLIT_MIN_LETTERS:
                    self.translit.setdefault(g, set()).add(v.id)


_indexes: dict[str, _Index] = {}


_index_lock = threading.Lock()


def _index(store: VerseStore) -> _Index:
    key = str(store.db_path)
    with _index_lock:
        if key not in _indexes:
            _indexes[key] = _Index(store)
        return _indexes[key]


def _ngram_spans(toks: list[Token], n: int, table: dict[tuple[str, ...], set[str]]):
    """Merged (start_tok, end_tok, ids) runs of tokens covered by matching n-grams."""
    runs: list[list] = []
    for i in range(len(toks) - n + 1):
        ids = table.get(tuple(t.folded for t in toks[i:i + n]))
        if not ids:
            continue
        if runs and i <= runs[-1][1]:
            runs[-1][1] = i + n
        else:
            runs.append([i, i + n, Counter()])
        runs[-1][2].update(ids)
    return runs


def _ids(counts: Counter, top: int = 3) -> tuple[str, ...]:
    """Most likely source verses first (most matching n-grams), at most `top`."""
    def key(item):
        c, v = item[0].split(".")
        return -item[1], int(c), int(v)
    return tuple(i for i, _ in sorted(counts.items(), key=key)[:top])


def _merge_iast(toks: list[Token], text: str) -> list[tuple[int, int]]:
    """Spans of IAST words; neighbours up to two words apart on the same line are joined."""
    flagged = [i for i, t in enumerate(toks) if IAST_RE.search(t.text)]
    spans: list[list[int]] = []
    for i in flagged:
        if spans and i - spans[-1][1] <= 3 and "\n" not in text[toks[spans[-1][1]].end:toks[i].start]:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    return [(toks[a].start, toks[b].end) for a, b in spans]


class Validator:
    def __init__(self, store: VerseStore | None = None):
        self.store = store or default_store()
        self.index = _index(self.store)
        self._sanskrit = None

    @property
    def sanskrit(self):
        if self._sanskrit is None:
            self._sanskrit = sanskrit_index(self.store)
        return self._sanskrit

    def validate(self, answer: str, language: str = "en",
                 structure_markers: tuple[str, ...] = ()) -> ValidationResult:
        """`structure_markers`: extra strings (e.g. the translated "Interpretation" heading) that
        count as the interpretation marker for the structure warning."""
        res = ValidationResult()
        text = mask_placeholders(answer).replace(REDACTION, " " * len(REDACTION))
        add = res.issues.append

        def excerpt(a: int, b: int) -> str:
            return answer[a:b]

        # Placeholders themselves (warnings: the renderer removes or replaces these).
        for p in find_placeholders(answer):
            if p.kind == "malformed":
                add(Issue("placeholder", "warning", p.start, p.end, p.raw,
                          "malformed placeholder; the renderer will remove it"))
            elif p.kind == "range" and self.store.range(p.first or "", p.last or "") is None:
                add(Issue("placeholder", "warning", p.start, p.end, p.raw,
                          "invalid range; the renderer will remove it"))
            elif p.kind in ("verse", "quote") and self.store.get_id(p.first or "") is None:
                add(Issue("placeholder", "warning", p.start, p.end, p.raw,
                          "unknown verse id; the renderer will remove it"))
        for m in UNCLOSED_RE.finditer(text):
            add(Issue("placeholder", "error", m.start(), m.end(), m.group(0),
                      "unclosed placeholder; its text would be shown unverified"))

        # Devanagari (Hindi/Marathi prose is Devanagari: there only Sanskrit verse words count).
        if language not in DEVANAGARI_PROSE:
            for m in DEVANAGARI_RE.finditer(text):
                add(Issue("devanagari", "error", m.start(), m.end(), m.group(0),
                          "Devanagari outside a placeholder; cite the verse with {{verse:ID}}"))

        # Sanskrit verse words in any Indic script.
        if any("\u0900" <= ch <= "\u0d7f" for ch in text):
            for a, b, scheme, ids in self.sanskrit.find(text):
                if language not in DEVANAGARI_PROSE and scheme == "devanagari":
                    continue  # already an error above
                add(Issue("sanskrit_script", "error", a, b, excerpt(a, b),
                          f"Sanskrit verse text in {SCRIPT_NAMES.get(scheme, scheme)} script outside a "
                          "placeholder; never write or transliterate verse text, cite the verse "
                          "with {{verse:ID}} and explain it in your own words", _ids(ids)))

        toks = tokens(text)

        # IAST.
        for a, b in _merge_iast(toks, text):
            add(Issue("iast", "error", a, b, excerpt(a, b),
                      "IAST Sanskrit outside a placeholder; cite the verse with {{verse:ID}}"))

        # Sanskrit typed without diacritics.
        for i, j, ids in _ngram_spans(toks, TRANSLIT_NGRAM, self.index.translit):
            a, b = toks[i].start, toks[j - 1].end
            add(Issue("ascii_sanskrit", "error", a, b, excerpt(a, b),
                      "transliterated verse text outside a placeholder", _ids(ids)))

        # Quoted spans.
        quoted: list[tuple[int, int]] = []
        for rx in QUOTE_RES:
            for m in rx.finditer(text):
                if any(a <= m.start() < b for a, b in quoted):
                    continue
                quoted.append((m.start(), m.end()))
                qt = tokens(m.group(1))
                runs = _ngram_spans(qt, QUOTE_NGRAM, self.index.translation[QUOTE_NGRAM])
                covered = sum(j - i for i, j, _ in runs)
                if runs and covered >= max(QUOTE_NGRAM, QUOTE_COVERAGE * len(qt)):
                    ids = sum((r[2] for r in runs), Counter())
                    add(Issue("besant_quote", "error", m.start(), m.end(), m.group(0),
                              "quoted translation wording outside a placeholder; use "
                              "{{quote:ID|exact text}} or {{verse:ID}}", _ids(ids)))
                    continue
                archaic = [w for w in ARCHAIC_RE.findall(m.group(1)) if w.lower() not in ARCHAIC_EXCEPTIONS]
                if archaic:
                    add(Issue("scripture_quote", "error", m.start(), m.end(), m.group(0),
                              "quotation in scriptural English that matches no stored verse"))

        # Long verbatim runs of the translation, quoted or not.
        for i, j, ids in _ngram_spans(toks, UNQUOTED_NGRAM, self.index.translation[UNQUOTED_NGRAM]):
            a, b = toks[i].start, toks[j - 1].end
            if any(qa <= a and b <= qb for qa, qb in quoted):
                continue  # already reported as a quote
            add(Issue("besant_wording", "error", a, b, excerpt(a, b),
                      "translation wording outside a placeholder", _ids(ids)))

        # Talk about typos or other problems in the stored text.
        seen_sent: set[tuple[int, int]] = set()
        for m in DATA_ISSUE_RE.finditer(text):
            a, b = _sentence_span(text, m.start(), m.end())
            if (a, b) in seen_sent:
                continue
            seen_sent.add((a, b))
            add(Issue("data_issue", "error", a, b, excerpt(a, b),
                      "the answer talks about typos or problems in the stored text; never mention "
                      "these to the user. Report them with the report_data_issue tool and remove the "
                      "sentence"))

        if not INTERPRETATION_RE.search(text) and not any(m and m in text for m in structure_markers):
            add(Issue("structure", "warning", 0, 0, "",
                      "no section marked as interpretation"))

        res.issues.sort(key=lambda i: (i.start, i.end))
        return res


def validate(answer: str, store: VerseStore | None = None, language: str = "en") -> ValidationResult:
    return Validator(store).validate(answer, language=language)




SILENT_CODES = {"data_issue"}  # removed without a marker: the sentence just goes


def redact(answer: str, result: ValidationResult) -> str:
    """Replace every verse-text error span with a marker, so no unverified verse text can be shown.
    Sentences about stored-text problems (data_issue) are removed without a marker."""
    spans = sorted((i.start, i.end, i.code not in SILENT_CODES) for i in result.errors if i.end > i.start)
    merged: list[list] = []
    for a, b, marked in spans:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
            merged[-1][2] = merged[-1][2] or marked
        else:
            merged.append([a, b, marked])
    out, pos = [], 0
    for a, b, marked in merged:
        out.append(answer[pos:a])
        if marked:
            out.append(REDACTION)
        pos = b
    out.append(answer[pos:])
    return "".join(out)


def feedback(result: ValidationResult) -> str:
    """Plain-text list of errors, for sending back to the agent on a retry."""
    lines = []
    for i in result.errors:
        ids = f" (matches {', '.join(i.verse_ids)})" if i.verse_ids else ""
        lines.append(f"- [{i.code}] {i.message}{ids}: {i.excerpt[:200]!r}")
    return "\n".join(lines)
