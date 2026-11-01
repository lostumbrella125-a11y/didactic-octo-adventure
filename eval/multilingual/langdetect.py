"""Answer-language detection for the multilingual eval (no external dependencies).

Eval language codes: en, hi, hi-Latn (Hinglish: Hindi in Latin script), mr, ta, te, kn, ml, bn, gu.

How it decides:
1. `prose_for_detection` removes what is not the model's own prose in the user's language:
   placeholders ({{verse:…}}, {{quote:…|…}}), inline quotes (“…” (2.47), "…"), verse ids and
   other numbers, Markdown symbols, words with IAST diacritics, and known proper names / Gita terms
   written in Latin script (Krishna, Arjuna, Gita, BG, Besant, …).
2. The dominant script is found by counting letters per Unicode block.
3. Devanagari is split into Hindi vs Marathi with function-word markers; Latin is split into
   English vs Hinglish the same way. Every other script maps to exactly one language.

`detect(text)` returns the eval language code, or None when there is too little text (fewer than
`MIN_LETTERS` letters) or the markers are a tie.
"""
from __future__ import annotations

import re
import unicodedata

SCRIPTS: dict[str, tuple[int, int]] = {
    "deva": (0x0900, 0x097F),
    "beng": (0x0980, 0x09FF),
    "gujr": (0x0A80, 0x0AFF),
    "taml": (0x0B80, 0x0BFF),
    "telu": (0x0C00, 0x0C7F),
    "knda": (0x0C80, 0x0CFF),
    "mlym": (0x0D00, 0x0D7F),
}
SCRIPT_LANG = {"beng": "bn", "gujr": "gu", "taml": "ta", "telu": "te", "knda": "kn", "mlym": "ml"}
LANG_SCRIPT = {"en": "latn", "hi-Latn": "latn", "hi": "deva", "mr": "deva",
               **{v: k for k, v in SCRIPT_LANG.items()}}
EVAL_LANGUAGES = ("en", "hi", "hi-Latn", "ta", "te", "kn", "ml", "mr", "bn", "gu")
MIN_LETTERS = 12

# ------------------------------------------------------------------ markers
def _words(s: str) -> frozenset[str]:
    return frozenset(s.split())


# Devanagari function words that differ between Hindi and Marathi.
HI_MARKERS = _words("""है हैं था थी थे नहीं और में का की के को से यह वह ये वे क्या कैसे भी लिए
होता होती होते करता करती करते करना कहते कहती कहा गया गई किया जाता जाती जा सकता सकती सकते
हम आप मैं मुझे मेरा मेरी मेरे अपने अपनी उन्होंने इस उस इसे उसे जब तब कुछ बहुत रहा रही रहे
हूँ हूं हो पर लेकिन ही बारे वाले वाली""")
MR_MARKERS = _words("""आहे आहेत नाही नाहीत आणि मध्ये मधील काय कसे कशी मला तुम्हाला तुम्ही आम्ही आपण
होते होता होती असते असतो असतात असे अशी म्हणजे म्हणून म्हणतात सांगतात सांगते सांगितले केले
करतो करते करतात करावे करू पण ते त्या त्याचा त्याची त्याचे ह्या येथे तेथे आपल्याला
त्यांना त्यांनी माझा माझी माझे तुमचा तुमची तुमचे शकता शकतो शकते वाटते वाटतो झाले झाली
नसते जाते जातो कोणते कोणता होय""")
# जो / तो ("who ... he") are shared by Hindi and Marathi, so they are not markers for either.
# Marathi postpositions are written joined to the noun: गीतेच्या, कृष्णाला, जीवनात, रागाबद्दल.
MR_SUFFIX = re.compile(r"(?:(?<=[\u0915-\u0939\u093E-\u094D])तो|च्या|च्यात|(?<!व)ाला|ांना|ांनी|ातील|ामध्ये|बद्दल|विषयी|मधून|पासून|साठी|ाचा|ाची|ाचे)$")

# Latin function words: Hinglish (romanised Hindi) vs English.
HINGLISH_MARKERS = _words("""hai hain ho hoon hun tha thi nahi nahin na mat ka ki ke ko se mein
main aur ya bhi toh kya kaise kyun kyon kab kahan jab tab yeh ye woh wo voh inka unka
mera meri mere mujhe tum tumhe tumhara aap aapko aapka apna apni apne hum humein hamara hamesha
kuch bahut sab koi karna karo karte karta karti kiya kar raha rahi rahe sakta sakti sakte hota
hoti hote jaata jata jaati jati gaya gayi kehte kehti kaha kahte lagta lagti chahiye liye baare
matlab lekin par phir agar jaise waise sirf bas wahi yahi dil mann apko""")
EN_MARKERS = _words("""the a an is are was were be been being am of to in on at for from with by about
as into that this these those it its and or but not no if then than so what how why when where who
which you your yours he his she her they their them we our us i my me does do did done has have
had will would can could should may might must there here also only just very""")

# Proper names and Gita terms commonly written in Latin script inside any answer.
NAMES = _words("""krishna krsna krishn arjuna arjun gita geeta bhagavad bhagavadgita bg sanjaya sanjay
dhritarashtra duryodhana kurukshetra besant annie iast sanskrit vyasa hari vasudeva partha
kaunteya bharata pandava pandavas kauravas om""")

IAST_CHARS = "āīūṛṝḷḹṃṁḥṅñṭḍṇśṣĀĪŪṚṜḶṂṀḤṄÑṬḌṆŚṢ"

PLACEHOLDER_RE = re.compile(r"\{\{.*?\}\}", re.DOTALL)
CURLY_QUOTE_RE = re.compile(r"“[^”]*”(?:\s*\(\s*[^()]{0,30}\))?")
STRAIGHT_QUOTE_RE = re.compile(r"\"[^\"\n]*\"(?:\s*\(\s*\d{1,2}[.:]\d{1,3}[^()]{0,20}\))?")
NUM_RE = re.compile(r"\d+(?:[.:]\d+)*")
MD_RE = re.compile(r"[*_`#>|\[\]()~-]+")


def _script_of(ch: str) -> str | None:
    cp = ord(ch)
    if ("a" <= ch.lower() <= "z") or (0x00C0 <= cp <= 0x024F) or (0x1E00 <= cp <= 0x1EFF):
        return "latn"
    for name, (lo, hi) in SCRIPTS.items():
        if lo <= cp <= hi:
            return name
    return None


def _is_letter(ch: str) -> bool:
    cat = unicodedata.category(ch)
    # Indic vowel signs and viramas are marks (Mn/Mc); count them with their script.
    return cat.startswith("L") or cat in ("Mn", "Mc")


def prose_for_detection(text: str) -> str:
    """The text with placeholders, quotes, verse ids, Markdown, IAST words and Latin proper
    names removed."""
    s = PLACEHOLDER_RE.sub(" ", text or "")
    s = CURLY_QUOTE_RE.sub(" ", s)
    s = STRAIGHT_QUOTE_RE.sub(" ", s)
    s = NUM_RE.sub(" ", s)
    s = MD_RE.sub(" ", s)
    words = []
    for w in s.split():
        core = w.strip(".,;:!?'’‘\"“”…—–")
        if not core:
            continue
        if any(c in IAST_CHARS for c in core):
            continue
        if core.lower() in NAMES or core.lower().rstrip("'s’") in NAMES:
            continue
        words.append(w)
    return " ".join(words)


def script_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ch in text:
        if not _is_letter(ch):
            continue
        sc = _script_of(ch)
        if sc:
            counts[sc] = counts.get(sc, 0) + 1
    return counts


def script_fraction(text: str, script: str) -> float:
    """Share of letters in `text` that belong to `script` (latn, deva, taml, …)."""
    c = script_counts(text)
    total = sum(c.values())
    return c.get(script, 0) / total if total else 0.0


def dominant_script(text: str) -> tuple[str | None, float, int]:
    c = script_counts(text)
    total = sum(c.values())
    if not total:
        return None, 0.0, 0
    sc = max(c, key=c.get)
    return sc, c[sc] / total, total


def _tokens(text: str) -> list[str]:
    return [t.strip(".,;:!?'’‘\"“”…—–()").lower() for t in text.split()]


def marker_scores_deva(text: str) -> tuple[int, int]:
    toks = [t for t in _tokens(text) if t]
    hi = sum(t in HI_MARKERS for t in toks)
    mr = sum(t in MR_MARKERS for t in toks) + sum(bool(MR_SUFFIX.search(t)) for t in toks if t not in MR_MARKERS)
    return hi, mr


def marker_scores_latn(text: str) -> tuple[int, int]:
    toks = [t for t in _tokens(text) if t]
    return sum(t in EN_MARKERS for t in toks), sum(t in HINGLISH_MARKERS for t in toks)


def detect(text: str, *, clean: bool = True) -> str | None:
    s = prose_for_detection(text) if clean else (text or "")
    sc, _, total = dominant_script(s)
    if sc is None or total < MIN_LETTERS:
        return None
    if sc in SCRIPT_LANG:
        return SCRIPT_LANG[sc]
    if sc == "deva":
        hi, mr = marker_scores_deva(s)
        return "hi" if hi > mr else "mr" if mr > hi else None
    en, hg = marker_scores_latn(s)
    return "en" if en > hg else "hi-Latn" if hg > en else None


def explain(text: str) -> dict:
    s = prose_for_detection(text)
    sc, frac, total = dominant_script(s)
    out = {"detected": detect(text), "script": sc, "script_share": round(frac, 3), "letters": total}
    if sc == "deva":
        out["markers"] = dict(zip(("hi", "mr"), marker_scores_deva(s), strict=False))
    elif sc == "latn":
        out["markers"] = dict(zip(("en", "hi-Latn"), marker_scores_latn(s), strict=False))
    return out
