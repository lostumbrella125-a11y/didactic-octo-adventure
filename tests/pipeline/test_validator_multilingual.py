"""Language-aware validator: Indian-language prose passes; Sanskrit verse text outside
placeholders fails in every script."""

from __future__ import annotations

import pytest
from indic_transliteration import sanscript

from validator import Validator, redact

HI = ("गीता इस सवाल का सीधा जवाब देती है।\n\n**प्रासंगिक श्लोक:**\n\n{{verse:2.47}}\n"
      "कृष्ण कहते हैं कि हमारा अधिकार केवल कर्म पर है, फल पर नहीं।\n\n**व्याख्या (शास्त्र नहीं):** "
      "परीक्षा की तैयारी पूरे मन से कीजिए, पर नतीजे की चिंता को अपने ऊपर हावी मत होने दीजिए। "
      "क्रोध आने पर कुछ देर रुकिए और गहरी साँस लीजिए; कृष्ण अर्जुन को मन शांत रखने की सीख देते हैं। "
      "स्थितप्रज्ञ व्यक्ति सुख-दुख में समान रहता है।\n")
MR = ("होय, गीता याबद्दल थेट बोलते.\n\n**संबंधित श्लोक:**\n\n{{verse:2.47}}\n"
      "कृष्ण सांगतात की आपला अधिकार फक्त कर्मावर आहे, फळावर नाही.\n\n**विवेचन (शास्त्रवचन नव्हे):** "
      "अभ्यास मन लावून करा आणि निकालाची चिंता सोडा. राग आला तर थोडा वेळ थांबा; धर्म आणि कर्तव्य "
      "यांचा विचार करा.\n")
TA = ("ஆம், கீதை இதை நேரடியாகப் பேசுகிறது.\n\n**தொடர்புடைய வசனங்கள்:**\n\n{{verse:2.47}}\n"
      "செயலில் மட்டுமே உனக்கு உரிமை, அதன் பலனில் அல்ல என்று கிருஷ்ணர் கூறுகிறார்.\n\n"
      "**விளக்கம் (வேதவாக்கு அல்ல):** உங்கள் முழு முயற்சியையும் செய்யுங்கள்; முடிவைப் பற்றிய கவலை "
      "உங்களைத் தடுக்க வேண்டாம். பகவத் கீதை கர்ம யோகத்தைப் பற்றி விளக்குகிறது; கோபம் மனக் குழப்பத்தை "
      "உண்டாக்குகிறது என்று கிருஷ்ணர் அர்ஜுனனுக்குச் சொல்கிறார்.\n")
ML = ("അതെ, ഗീത ഇതിനെക്കുറിച്ച് നേരിട്ട് പറയുന്നു.\n\n**പ്രസക്തമായ ശ്ലോകങ്ങൾ:**\n\n{{verse:2.47}}\n"
      "കർമ്മത്തിൽ മാത്രമാണ് നിനക്ക് അവകാശം, ഫലത്തിലല്ല എന്ന് കൃഷ്ണൻ പറയുന്നു.\n\n"
      "**വ്യാഖ്യാനം (ശാസ്ത്രവാക്യമല്ല):** ഫലത്തെക്കുറിച്ചുള്ള ഉത്കണ്ഠ വിട്ട് ജോലി നന്നായി ചെയ്യുക.\n")
HINGLISH = ("Haan, Gita is baare mein seedhe baat karti hai.\n\n**Sambandhit shlok:**\n\n{{verse:2.47}}\n"
            "Krishna kehte hain ki hamara adhikaar sirf karm par hai, phal par nahin.\n\n"
            "**Vyakhya (shastra nahin):** Gussa aaye to thoda ruko, gehri saans lo, aur apna kaam "
            "poore mann se karo.\n")


@pytest.fixture(scope="module")
def v(store):
    return Validator(store)


def codes(res):
    return {i.code for i in res.errors}


@pytest.mark.parametrize("language,text", [("hi", HI), ("mr", MR), ("ta", TA), ("ml", ML), ("hi", HINGLISH)])
def test_indian_language_prose_is_accepted(v, language, text):
    res = v.validate(text, language=language)
    assert res.ok, [(i.code, i.excerpt) for i in res.errors]


def test_devanagari_prose_still_rejected_for_english_and_tamil(v):
    assert "devanagari" in codes(v.validate("Krishna says कर्म करो.", language="en"))
    assert "devanagari" in codes(v.validate("கிருஷ்ணர் கர்ம करो என்கிறார்.", language="ta"))


def _verse(store, vid):
    return store.get_id(vid)


@pytest.mark.parametrize("language", ["en", "hi", "mr", "ta", "te", "kn", "ml", "bn", "gu"])
def test_sanskrit_in_devanagari_rejected(v, store, language):
    line = _verse(store, "2.47").sanskrit.split("\n")[0]
    res = v.validate(f"As Krishna says: {line}\n\nInterpretation: act.", language=language)
    assert codes(res) & {"devanagari", "sanskrit_script"}, language
    out = redact(f"x {line} y", v.validate(f"x {line} y", language=language))
    assert "फलेषु" not in out


@pytest.mark.parametrize("language", ["hi", "mr"])
def test_partial_sanskrit_phrase_in_hindi_prose_rejected(v, language):
    text = HI.replace("स्थितप्रज्ञ व्यक्ति", "जैसा कहा है — मा फलेषु कदाचन — स्थितप्रज्ञ व्यक्ति")
    res = v.validate(text, language=language)
    assert "sanskrit_script" in codes(res)
    assert any("2.47" in i.verse_ids for i in res.errors)


def test_sanskrit_with_different_word_splits_rejected(v):
    res = v.validate("गीता कहती है: सर्व धर्मान् परित्यज्य मामेकं शरणं व्रज", language="hi")
    assert "sanskrit_script" in codes(res)


@pytest.mark.parametrize("language", ["en", "hi", "ta", "ml"])
def test_sanskrit_in_iast_and_ascii_rejected(v, store, language):
    iast = _verse(store, "2.47").transliteration.split("\n")[0]
    assert "iast" in codes(v.validate(f"Krishna: {iast}", language=language))
    assert "ascii_sanskrit" in codes(v.validate("Krishna: karmany evadhikaras te ma phalesu kadacana",
                                                language=language))


@pytest.mark.parametrize("script", ["tamil", "malayalam", "telugu", "kannada", "bengali", "gujarati"])
@pytest.mark.parametrize("language", ["ta", "ml", "en", "hi"])
def test_sanskrit_transliterated_into_indic_scripts_rejected(v, store, script, language):
    for vid in ("2.47", "18.66"):
        verse = sanscript.transliterate(_verse(store, vid).sanskrit, sanscript.DEVANAGARI, script)
        first_line = verse.split("\n")[0]
        res = v.validate(f"{TA}\n{first_line}\n", language=language)
        assert "sanskrit_script" in codes(res), (script, language, vid)
        assert any(vid in i.verse_ids for i in res.errors if i.code == "sanskrit_script")
        out = redact(f"x {first_line} y", v.validate(f"x {first_line} y", language=language))
        assert first_line not in out


def test_hand_written_tamil_sanskrit_with_word_splits_rejected(v):
    res = v.validate("கீதை சொல்கிறது: சர்வ தர்மான் பரித்யஜ்ய மாம் ஏகம் சரணம் வ்ரஜ", language="ta")
    assert "sanskrit_script" in codes(res)


def test_english_checks_unchanged_in_other_languages(v):
    q = '"Thy business is with the action only, never with its fruits"'
    for language in ("en", "ta", "hi"):
        assert "besant_quote" in codes(v.validate(f"{TA} {q}", language=language))
        assert "data_issue" in codes(v.validate("The stored Sanskrit of 4.6 may contain a typo.", language=language))


def test_localized_structure_marker(v):
    res = v.validate(TA, language="ta", structure_markers=("விளக்கம் (வேதவாக்கு அல்ல)",))
    assert not any(i.code == "structure" for i in res.issues)
    res = v.validate(TA, language="ta")
    assert any(i.code == "structure" for i in res.warnings)


def test_placeholders_are_never_flagged(v):
    for language in ("hi", "ta"):
        assert v.validate("{{verse:2.47}}\n{{quote:2.47|Thy business is with the action only}}",
                          language=language).ok
