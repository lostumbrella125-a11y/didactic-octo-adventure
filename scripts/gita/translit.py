"""Mechanical Devanagari -> IAST transliteration (rule-based, no dictionary).

Used (1) to compare GRETIL's IAST with Besant's Devanagari when aligning verse
numbers, and (2) as a clearly-flagged fallback transliteration if GRETIL has no
counterpart for a verse. It never adds or changes words; it only maps letters.
"""
import re
import unicodedata

VIRAMA = "्"
CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ṅ",
    "च": "c", "छ": "ch", "ज": "j", "झ": "jh", "ञ": "ñ",
    "ट": "ṭ", "ठ": "ṭh", "ड": "ḍ", "ढ": "ḍh", "ण": "ṇ",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "ळ": "ḷ",
    "श": "ś", "ष": "ṣ", "स": "s", "ह": "h",
}
VOWELS = {
    "अ": "a", "आ": "ā", "इ": "i", "ई": "ī", "उ": "u", "ऊ": "ū",
    "ऋ": "ṛ", "ॠ": "ṝ", "ऌ": "ḷ", "ॡ": "ḹ", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
}
SIGNS = {
    "ा": "ā", "ि": "i", "ी": "ī", "ु": "u", "ू": "ū",
    "ृ": "ṛ", "ॄ": "ṝ", "ॢ": "ḷ", "ॣ": "ḹ",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
}
OTHER = {
    "ं": "ṃ", "ः": "ḥ", "ँ": "m̐", "ऽ": "'", "।": "|", "॥": "||", "ॐ": "oṃ",
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4", "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
}
IGNORE = {"़", "‌", "‍"}  # nukta, ZWNJ, ZWJ


def deva_to_iast(text):
    text = unicodedata.normalize("NFC", text)
    out = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in IGNORE:
            i += 1
            continue
        if ch in CONS:
            out.append(CONS[ch])
            nxt = text[i + 1] if i + 1 < len(text) else ""
            while nxt in IGNORE and nxt:
                i += 1
                nxt = text[i + 1] if i + 1 < len(text) else ""
            if nxt == VIRAMA:
                i += 2
                continue
            if nxt in SIGNS:
                out.append(SIGNS[nxt])
                i += 2
                continue
            out.append("a")
            i += 1
            continue
        if ch in VOWELS:
            out.append(VOWELS[ch])
        elif ch in OTHER:
            out.append(OTHER[ch])
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def skeleton(iast):
    """Letters only, for fuzzy comparison: drop spaces, hyphens, punctuation, digits,
    and fold anusvara/nasal spellings that editions write differently."""
    s = unicodedata.normalize("NFC", iast.lower())
    s = re.sub(r"[ṃṁ]", "m", s)
    s = re.sub(r"[ṅñṇn](?=[kgcjṭḍtdpb])", "m", s)
    s = re.sub(r"[^a-zāīūṛṝḷḹṅñṭḍṇśṣḥm']", "", s)
    return s.replace("'", "")
