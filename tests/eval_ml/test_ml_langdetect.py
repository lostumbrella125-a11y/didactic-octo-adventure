"""Language detector: each language positive/negative, Hindi vs Marathi, Hinglish vs English, mixed text."""
import langdetect as L
import ml_helpers as H
import pytest


def full(code):
    p = H.PROSE[code]
    return "\n\n".join([p["summary"], p["heading"], p["interp"], p["meaning"]])


@pytest.mark.parametrize("code", ["en", *H.LANG_CODES])
def test_positive(code):
    assert L.detect(full(code)) == code


@pytest.mark.parametrize("code", ["en", *H.LANG_CODES])
def test_negative(code):
    others = [c for c in ["en", *H.LANG_CODES] if c != code]
    for o in others:
        assert L.detect(full(o)) != code, (o, code)


def test_hindi_vs_marathi():
    assert L.detect("मुझे बहुत गुस्सा आता है और मैं इसे कैसे रोकूँ, यह समझ नहीं आता।") == "hi"
    assert L.detect("मला खूप राग येतो आणि तो कसा थांबवायचा हे मला समजत नाही.") == "mr"
    assert L.detect("कृष्ण कहते हैं कि कर्म करना तुम्हारा अधिकार है।") == "hi"
    assert L.detect("कृष्ण सांगतात की कर्म करणे हा तुमचा अधिकार आहे.") == "mr"


def test_hinglish_vs_english():
    assert L.detect("Mujhe gussa bahut aata hai, kya karun?") == "hi-Latn"
    assert L.detect("I get very angry, what should I do about it?") == "en"
    # English loanwords inside Hinglish don't make it English
    assert L.detect("Mujhe exam ki tension hai aur result ka darr lagta hai.") == "hi-Latn"
    # Hindi names inside English don't make it Hinglish
    assert L.detect("Krishna tells Arjuna that the mind is restless but can be trained.") == "en"


def test_mixed_text_ignores_ids_quotes_placeholders_and_names():
    ta = ("கிருஷ்ணர் 2.47 இல் இதைச் சொல்கிறார்: “Thy business is with the action only, never with its fruits” "
          "(2.47). {{verse:2.47}} {{quote:2.48|Perform action, O Dhananjaya}} Krishna, Arjuna, Gita, BG 2.47. "
          "செயலில் கவனம் செலுத்துங்கள், பலனில் அல்ல.")
    assert L.detect(ta) == "ta"
    hi = ("कृष्ण कहते हैं कि फल की चिंता मत करो। “Thy business is with the action only, never with its fruits; "
          "so let not the fruit of action be thy motive” (2.47) *karmaṇy evādhikāras te* {{verse:2.47}}")
    assert L.detect(hi) == "hi"
    hg = ("Krishna kehte hain ki karm karo aur phal ki chinta mat karo. “Thy business is with the action only, "
          "never with its fruits; so let not the fruit of action be thy motive, nor be thou to inaction attached” "
          "(2.47) — Annie Besant. {{verse:2.47}} 2.47, 2.48")
    assert L.detect(hg) == "hi-Latn"


def test_english_quote_alone_is_not_prose():
    s = "“Thy business is with the action only, never with its fruits” (2.47) {{verse:2.47}}"
    assert L.detect(s) is None


def test_too_short_is_none():
    assert L.detect("गीता 2.22") is None
    assert L.detect("BG 2.22") is None
    assert L.detect("") is None


def test_script_helpers():
    assert L.script_fraction("அது என்ன", "taml") == 1.0
    assert L.dominant_script("abc ಕನ್ನಡ ಭಾಷೆ")[0] == "knda"
    assert L.explain(full("mr"))["markers"]["mr"] > L.explain(full("mr"))["markers"]["hi"]
