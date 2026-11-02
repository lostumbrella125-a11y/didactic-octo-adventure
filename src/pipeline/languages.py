"""Answer languages (CONTRACT section 2): names, scripts, fixed headings, the Hinglish rule."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .interface import LANGUAGES


@dataclass(frozen=True)
class Lang:
    code: str
    english_name: str
    native_name: str
    script: str  # how to describe the script to the model
    verses_heading: str
    interpretation_heading: str
    redacted_note: str
    gita: str = "Bhagavad Gita"  # name used before a verse id in the read-aloud text


LANGS: dict[str, Lang] = {
    "en": Lang("en", "English", "English", "Latin script",
               "Relevant verses", "Interpretation (not scripture)",
               "Some text in this answer was removed because it looked like verse text that did not "
               "come from the database."),
    "hi": Lang("hi", "Hindi", "हिन्दी", "Devanagari script",
               "प्रासंगिक श्लोक", "व्याख्या (शास्त्र नहीं)",
               "इस उत्तर का कुछ हिस्सा हटा दिया गया, क्योंकि वह डेटाबेस से न आया श्लोक-पाठ लग रहा था।", gita="भगवद्गीता"),
    "ta": Lang("ta", "Tamil", "தமிழ்", "Tamil script",
               "தொடர்புடைய வசனங்கள்", "விளக்கம் (வேதவாக்கு அல்ல)",
               "தரவுத்தளத்திலிருந்து வராத வசன உரை போல் தோன்றியதால் இந்தப் பதிலின் சில பகுதி நீக்கப்பட்டது.", gita="பகவத் கீதை"),
    "te": Lang("te", "Telugu", "తెలుగు", "Telugu script",
               "సంబంధిత శ్లోకాలు", "వివరణ (శాస్త్రం కాదు)",
               "డేటాబేస్ నుండి రాని శ్లోక పాఠంలా కనిపించినందున ఈ సమాధానంలో కొంత భాగం తొలగించబడింది.", gita="భగవద్గీత"),
    "kn": Lang("kn", "Kannada", "ಕನ್ನಡ", "Kannada script",
               "ಸಂಬಂಧಿತ ಶ್ಲೋಕಗಳು", "ವ್ಯಾಖ್ಯಾನ (ಶಾಸ್ತ್ರವಲ್ಲ)",
               "ಡೇಟಾಬೇಸ್‌ನಿಂದ ಬಾರದ ಶ್ಲೋಕ ಪಠ್ಯದಂತೆ ಕಂಡಿದ್ದರಿಂದ ಈ ಉತ್ತರದ ಕೆಲವು ಭಾಗವನ್ನು ತೆಗೆದುಹಾಕಲಾಗಿದೆ.", gita="ಭಗವದ್ಗೀತೆ"),
    "ml": Lang("ml", "Malayalam", "മലയാളം", "Malayalam script",
               "പ്രസക്തമായ ശ്ലോകങ്ങൾ", "വ്യാഖ്യാനം (ശാസ്ത്രവാക്യമല്ല)",
               "ഡാറ്റാബേസിൽ നിന്നല്ലാത്ത ശ്ലോകപാഠം പോലെ തോന്നിയതിനാൽ ഈ ഉത്തരത്തിന്റെ ചില ഭാഗം നീക്കം ചെയ്തു.", gita="ഭഗവദ്ഗീത"),
    "mr": Lang("mr", "Marathi", "मराठी", "Devanagari script",
               "संबंधित श्लोक", "विवेचन (शास्त्रवचन नव्हे)",
               "या उत्तराचा काही भाग काढून टाकला, कारण तो डेटाबेसमधून न आलेला श्लोक-पाठ वाटत होता.", gita="भगवद्गीता"),
    "bn": Lang("bn", "Bengali", "বাংলা", "Bengali script",
               "প্রাসঙ্গিক শ্লোক", "ব্যাখ্যা (শাস্ত্রবাক্য নয়)",
               "ডেটাবেস থেকে না আসা শ্লোকের পাঠ বলে মনে হওয়ায় এই উত্তরের কিছু অংশ সরানো হয়েছে।", gita="ভগবদ্গীতা"),
    "gu": Lang("gu", "Gujarati", "ગુજરાતી", "Gujarati script",
               "સંબંધિત શ્લોકો", "અર્થઘટન (શાસ્ત્ર નથી)",
               "ડેટાબેઝમાંથી ન આવેલો શ્લોક-પાઠ લાગતો હોવાથી આ જવાબનો થોડો ભાગ દૂર કરવામાં આવ્યો છે.", gita="ભગવદ્ ગીતા"),
}
# Hindi written in Latin letters (CONTRACT section 2, Hinglish rule).
HINGLISH = Lang("hi", "Hinglish (Hindi written in Latin script)", "Hinglish", "Latin script",
                "Sambandhit shlok", "Vyakhya (shastra nahin)",
                "Is uttar ka kuch hissa hata diya gaya, kyunki woh database se na aaya shlok-paath lag raha tha.")

assert set(LANGS) == set(LANGUAGES)

_LETTER = re.compile(r"[^\W\d_]")


def latin_share(text: str) -> float:
    """Share of letters in `text` that are Latin (a-z with or without diacritics)."""
    letters = _LETTER.findall(text)
    # Indic vowel signs are marks (category M), not letters; count them with their script.
    marks = [c for c in text if unicodedata.category(c).startswith("M") and ord(c) >= 0x0900]
    total = len(letters) + len(marks)
    if not total:
        return 0.0
    latin = sum(1 for c in letters if ord(c) < 0x0250 or 0x1E00 <= ord(c) <= 0x1EFF)
    return latin / total


def answer_lang(language: str, question: str) -> Lang:
    """The language and script to answer in. For `hi`, a question written mostly in Latin script
    is answered in Hinglish; otherwise in Devanagari Hindi."""
    lang = LANGS.get(language, LANGS["en"])
    if language == "hi" and latin_share(question) > 0.5:
        return HINGLISH
    return lang


def all_headings() -> tuple[list[str], list[str]]:
    """Every known "Relevant verses" and "Interpretation" heading (all languages + Hinglish)."""
    langs = [*LANGS.values(), HINGLISH]
    return [lg.verses_heading for lg in langs], [lg.interpretation_heading for lg in langs]
