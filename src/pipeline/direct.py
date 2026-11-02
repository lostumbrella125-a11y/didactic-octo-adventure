"""Direct-lookup shortcut: is the question only a verse reference?

"2.47", "BG 2.47", "chapter 4 verse 7", "Gita 18.66", "गीता 2.47", "२.४७", "2.62-2.63",
"அத்தியாயம் 2 ஸ்லோகம் 47", "explain 2.47" ... are answered by fetching the verse(s) and one
model call with no tools. A question with any other content ("what does 2.47 say about anger?")
goes to the agent.

Detection: Indic digits are mapped to ASCII, localized "chapter N verse M" phrases are rewritten
to "N.M", references are found with gita_search.query.parse_refs, their text is removed, and
what remains must be only reference words / filler (in any supported language) and punctuation.
"""

from __future__ import annotations

import re
import unicodedata

from gita_search.query import VerseRef, parse_refs
from render import Verse, VerseStore

MAX_DIRECT_VERSES = 6

# Words that may surround a bare reference (lower case). Anything else means a real question.
FILLER = set("""
bg bhg bhagavad bhagavadgita bhagwad bhagavat gita geeta gītā gitā bhagavad-gita srimad shrimad
chapter ch chap verse verses v vv shloka shlokas sloka slokas śloka adhyaya adhyay of the a and to
please pls explain meaning mean means what is whats what's tell me about show give read quote
say says text translation interpret interpretation number no
""".split()) | {
    # Hindi / Marathi
    "गीता", "भगवद्गीता", "भगवद्", "श्रीमद्भगवद्गीता", "श्रीमद्", "अध्याय", "श्लोक", "का", "की", "के",
    "अर्थ", "क्या", "है", "बताइए", "बताओ", "समझाइए", "समझाओ", "बताएं", "मतलब", "कृपया", "चा", "ची",
    "चे", "सांगा", "स्पष्ट", "करा", "काय", "आहे", "वां", "वाँ", "वें",
    # Tamil
    "கீதை", "பகவத்", "அத்தியாயம்", "ஸ்லோகம்", "சுலோகம்", "ஸ்லோகத்தின்", "வசனம்", "பொருள்", "என்ன",
    "விளக்கவும்", "விளக்குக", "கீதா",
    # Telugu
    "గీత", "భగవద్గీత", "అధ్యాయం", "శ్లోకం", "శ్లోకము", "అర్థం", "ఏమిటి", "వివరించండి",
    # Kannada
    "ಗೀತೆ", "ಭಗವದ್ಗೀತೆ", "ಅಧ್ಯಾಯ", "ಶ್ಲೋಕ", "ಅರ್ಥ", "ಏನು", "ವಿವರಿಸಿ",
    # Malayalam
    "ഗീത", "ഭഗവദ്ഗീത", "അധ്യായം", "ശ്ലോകം", "അർത്ഥം", "എന്താണ്", "വിശദീകരിക്കുക",
    # Bengali
    "গীতা", "ভগবদ্গীতা", "অধ্যায়", "শ্লোক", "অর্থ", "কী", "ব্যাখ্যা", "করুন",
    # Gujarati
    "ગીતા", "ભગવદ્ગીતા", "અધ્યાય", "શ્લોક", "અર્થ", "શું", "છે", "સમજાવો",
}
_CHAPTER_WORDS = ["chapter", "ch", "adhyaya", "अध्याय", "அத்தியாயம்", "అధ్యాయం", "ಅಧ್ಯಾಯ", "അധ്യായം",
                  "অধ্যায়", "અધ્યાય"]
_VERSE_WORDS = ["verse", "verses", "shloka", "sloka", "श्लोक", "ஸ்லோகம்", "சுலோகம்", "வசனம்", "శ్లోకం",
                "ಶ್ಲೋಕ", "ശ്ലോകം", "শ্লোক", "શ્લોક"]
_CW = "|".join(re.escape(w) for w in sorted(_CHAPTER_WORDS, key=len, reverse=True))
_VW = "|".join(re.escape(w) for w in sorted(_VERSE_WORDS, key=len, reverse=True))
# "अध्याय 2 श्लोक 47", "அத்தியாயம் 2, ஸ்லோகம் 47" (English forms are handled by parse_refs too)
_LOCAL_CH_V = re.compile(rf"(?:{_CW})\.?\s*(\d{{1,2}})\s*[,،]?\s*(?:{_VW})\.?\s*(\d{{1,3}})"
                         rf"(?:\s*(?:-|–|—|to)\s*(\d{{1,3}}))?", re.I)
_TOKEN = re.compile(r"[^\s\d.,:;!?()\[\]\"'“”‘’|।॥\-–—/&]+")


def _ascii_digits(text: str) -> str:
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)


def detect(question: str, store: VerseStore) -> list[VerseRef] | None:
    """The references if the question is only a verse reference (and every verse exists)."""
    text = _ascii_digits(unicodedata.normalize("NFC", question)).strip()
    if not text or len(text) > 120:
        return None
    text = _LOCAL_CH_V.sub(lambda m: f" {m.group(1)}.{m.group(2)}" + (f"-{m.group(3)}" if m.group(3) else "") + " ",
                           text)
    refs = parse_refs(text)
    if not refs:
        return None
    rest = _strip_refs(text)
    for tok in _TOKEN.findall(rest):
        if tok.lower() not in FILLER:
            return None
    total = 0
    for r in refs:
        if store.get(r.chapter, r.start) is None or store.get(r.chapter, r.end) is None:
            return None
        total += r.end - r.start + 1
    if total > MAX_DIRECT_VERSES:
        return None
    return refs


_REF_TEXT = re.compile(
    r"(?:chapter|ch\.?|adhyaya)\s*\w+\s*,?\s*(?:verses?|vv?\.|shlokas?|slokas?)\s*[\d\s,&\-–—to and]+"
    r"|(?:verses?|vv?\.|shlokas?|slokas?)\s*[\d\s,&\-–—]+(?:of|in|from)\s+(?:the\s+)?(?:chapter|ch\.?)\s*\w+"
    r"|\d{1,2}\s*[.:]\s*\d{1,3}(?:\s*(?:-|–|—|to|and|&)\s*(?:\d{1,2}\s*[.:]\s*)?\d{1,3})?",
    re.I)


def _strip_refs(text: str) -> str:
    return _REF_TEXT.sub(" ", text)


def verses_for(refs: list[VerseRef], store: VerseStore) -> list[Verse]:
    out: list[Verse] = []
    for r in refs:
        for n in range(r.start, r.end + 1):
            v = store.get(r.chapter, n)
            if v is not None and v not in out:
                out.append(v)
    return out


def placeholders_for(refs: list[VerseRef]) -> list[str]:
    return [f"{{{{verse:{r.chapter}.{r.start}}}}}" if r.single else
            f"{{{{verse:{r.chapter}.{r.start}-{r.chapter}.{r.end}}}}}" for r in refs]
