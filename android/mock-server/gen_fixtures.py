"""Regenerate android/mock-server/fixtures.json (used by the mock server and the app's tests).

    python3 android/mock-server/gen_fixtures.py

Verse fields are read verbatim from data/gita.sqlite (read-only). `user_script` is the
deterministic transliteration of the stored Devanagari (indic_transliteration, contract
section 6). Only the prose (summary, meaning lines, interpretation) is mock text written for
the tests; it is never scripture.
"""
import json
import sqlite3
from pathlib import Path

from indic_transliteration import sanscript

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DB = ROOT / "data" / "gita.sqlite"
LANGS = json.loads((ROOT / "docs/schemas/examples/LanguagesResponse.json").read_text())["languages"]
VERSES = ["2.47", "2.63"]
USER_SCRIPT = {"ta": "tamil", "te": "telugu", "kn": "kannada", "ml": "malayalam", "bn": "bengali", "gu": "gujarati"}

ANGER = "“From anger proceedeth delusion” (2.63)"

PROSE = {
    "en": {
        "summary": "Yes. The Gita speaks to this directly: act with full effort, but let go of anxiety about the result.\n\n",
        "verses": "**Relevant verses:**\n\n",
        "meaning": {"2.47": "Krishna tells Arjuna that our right is to the action alone, not to its results.",
                    "2.63": "Krishna explains how anger clouds judgment and leads a person to ruin."},
        "interp_heading": "**Interpretation (not scripture):**\n\n",
        "interp": "Put your full effort into the work in front of you and treat the outcome as something you cannot fully control.\n\n"
                  "- Notice when worry about results starts to take over.\n- Return your attention to the next concrete step.\n\n"
                  f"When anger rises, *pause* before acting; the Gita warns that {ANGER}.\n",
    },
    "hi": {
        "summary": "हाँ, गीता इस विषय पर सीधे बात करती है: पूरा प्रयास करें, पर परिणाम की चिंता छोड़ दें।\n\n",
        "verses": "**संबंधित श्लोक:**\n\n",
        "meaning": {"2.47": "कृष्ण अर्जुन से कहते हैं कि हमारा अधिकार केवल कर्म पर है, उसके फल पर नहीं।",
                    "2.63": "कृष्ण समझाते हैं कि क्रोध विवेक को ढक देता है और मनुष्य को विनाश की ओर ले जाता है।"},
        "interp_heading": "**व्याख्या (शास्त्र नहीं):**\n\n",
        "interp": "अपने सामने के काम में पूरा मन लगाइए और परिणाम को ऐसी चीज़ मानिए जो पूरी तरह आपके हाथ में नहीं है।\n\n"
                  "- ध्यान दीजिए कि कब परिणाम की चिंता हावी होने लगती है।\n- अपना ध्यान अगले ठोस कदम पर लौटाइए।\n\n"
                  f"जब क्रोध आए, तो कुछ करने से पहले *रुकिए*; गीता चेतावनी देती है: {ANGER}।\n",
    },
    "ta": {
        "summary": "ஆம், கீதை இதை நேரடியாகப் பேசுகிறது: முழு முயற்சி செய்யுங்கள், ஆனால் பலனைப் பற்றிய கவலையை விட்டுவிடுங்கள்.\n\n",
        "verses": "**தொடர்புடைய வசனங்கள்:**\n\n",
        "meaning": {"2.47": "செயலில் மட்டுமே உனக்கு உரிமை, அதன் பலனில் அல்ல என்று கிருஷ்ணர் கூறுகிறார்.",
                    "2.63": "கோபம் அறிவை மறைத்து மனிதனை அழிவுக்கு இட்டுச் செல்கிறது என்று கிருஷ்ணர் விளக்குகிறார்."},
        "interp_heading": "**விளக்கம் (வேதவாக்கு அல்ல):**\n\n",
        "interp": "உங்கள் முன் உள்ள வேலையில் முழு கவனம் செலுத்துங்கள்; முடிவு முழுவதும் உங்கள் கையில் இல்லை என்பதை ஏற்றுக்கொள்ளுங்கள்.\n\n"
                  "- பலனைப் பற்றிய கவலை எப்போது அதிகரிக்கிறது என்பதைக் கவனியுங்கள்.\n- அடுத்த சிறிய படியில் கவனத்தைத் திருப்புங்கள்.\n\n"
                  f"கோபம் வரும்போது, செயல்படுவதற்கு முன் *நிதானியுங்கள்*; {ANGER} என்று கீதை எச்சரிக்கிறது.\n",
    },
    "te": {
        "summary": "అవును, గీత దీని గురించి నేరుగా చెబుతుంది: పూర్తి ప్రయత్నం చేయండి, కానీ ఫలితం గురించి ఆందోళన వదిలేయండి.\n\n",
        "verses": "**సంబంధిత శ్లోకాలు:**\n\n",
        "meaning": {"2.47": "మనకు కర్మ చేయడంలోనే అధికారం ఉంది, దాని ఫలంలో కాదు అని కృష్ణుడు అర్జునుడికి చెబుతాడు.",
                    "2.63": "కోపం వివేకాన్ని కప్పివేసి మనిషిని నాశనానికి దారితీస్తుందని కృష్ణుడు వివరిస్తాడు."},
        "interp_heading": "**వివరణ (శాస్త్రం కాదు):**\n\n",
        "interp": "మీ ముందున్న పనిలో పూర్తి శ్రద్ధ పెట్టండి; ఫలితం పూర్తిగా మీ చేతిలో లేదని గుర్తించండి.\n\n"
                  "- ఫలితం గురించిన ఆందోళన ఎప్పుడు పెరుగుతుందో గమనించండి.\n- తదుపరి చిన్న అడుగుపై దృష్టి పెట్టండి.\n\n"
                  f"కోపం వచ్చినప్పుడు, ఏదైనా చేసే ముందు *ఆగండి*; {ANGER} అని గీత హెచ్చరిస్తుంది.\n",
    },
    "kn": {
        "summary": "ಹೌದು, ಗೀತೆ ಇದರ ಬಗ್ಗೆ ನೇರವಾಗಿ ಹೇಳುತ್ತದೆ: ಪೂರ್ಣ ಪ್ರಯತ್ನ ಮಾಡಿ, ಆದರೆ ಫಲದ ಚಿಂತೆಯನ್ನು ಬಿಡಿ.\n\n",
        "verses": "**ಸಂಬಂಧಿತ ಶ್ಲೋಕಗಳು:**\n\n",
        "meaning": {"2.47": "ನಮ್ಮ ಹಕ್ಕು ಕರ್ಮದ ಮೇಲೆ ಮಾತ್ರ, ಅದರ ಫಲದ ಮೇಲಲ್ಲ ಎಂದು ಕೃಷ್ಣನು ಅರ್ಜುನನಿಗೆ ಹೇಳುತ್ತಾನೆ.",
                    "2.63": "ಕೋಪವು ವಿವೇಕವನ್ನು ಮರೆಮಾಡಿ ಮನುಷ್ಯನನ್ನು ವಿನಾಶದತ್ತ ಒಯ್ಯುತ್ತದೆ ಎಂದು ಕೃಷ್ಣನು ವಿವರಿಸುತ್ತಾನೆ."},
        "interp_heading": "**ವ್ಯಾಖ್ಯಾನ (ಶಾಸ್ತ್ರವಲ್ಲ):**\n\n",
        "interp": "ನಿಮ್ಮ ಮುಂದಿರುವ ಕೆಲಸದಲ್ಲಿ ಪೂರ್ಣ ಗಮನ ಕೊಡಿ; ಫಲಿತಾಂಶ ಸಂಪೂರ್ಣವಾಗಿ ನಿಮ್ಮ ಕೈಯಲ್ಲಿಲ್ಲ ಎಂಬುದನ್ನು ಒಪ್ಪಿಕೊಳ್ಳಿ.\n\n"
                  "- ಫಲದ ಚಿಂತೆ ಯಾವಾಗ ಹೆಚ್ಚಾಗುತ್ತದೆ ಎಂಬುದನ್ನು ಗಮನಿಸಿ.\n- ಮುಂದಿನ ಸಣ್ಣ ಹೆಜ್ಜೆಯತ್ತ ಗಮನ ಹರಿಸಿ.\n\n"
                  f"ಕೋಪ ಬಂದಾಗ, ಏನಾದರೂ ಮಾಡುವ ಮೊದಲು *ನಿಲ್ಲಿ*; {ANGER} ಎಂದು ಗೀತೆ ಎಚ್ಚರಿಸುತ್ತದೆ.\n",
    },
    "ml": {
        "summary": "അതെ, ഗീത ഇതിനെക്കുറിച്ച് നേരിട്ട് പറയുന്നു: പൂർണ്ണമായി പരിശ്രമിക്കുക, എന്നാൽ ഫലത്തെക്കുറിച്ചുള്ള ആശങ്ക ഉപേക്ഷിക്കുക.\n\n",
        "verses": "**ബന്ധപ്പെട്ട ശ്ലോകങ്ങൾ:**\n\n",
        "meaning": {"2.47": "കർമ്മം ചെയ്യുന്നതിൽ മാത്രമാണ് നമ്മുടെ അവകാശം, അതിന്റെ ഫലത്തിൽ അല്ല എന്ന് കൃഷ്ണൻ അർജുനനോട് പറയുന്നു.",
                    "2.63": "ക്രോധം വിവേകത്തെ മറയ്ക്കുകയും മനുഷ്യനെ നാശത്തിലേക്ക് നയിക്കുകയും ചെയ്യുന്നുവെന്ന് കൃഷ്ണൻ വിശദീകരിക്കുന്നു."},
        "interp_heading": "**വ്യാഖ്യാനം (ശാസ്ത്രമല്ല):**\n\n",
        "interp": "നിങ്ങളുടെ മുന്നിലുള്ള ജോലിയിൽ പൂർണ്ണ ശ്രദ്ധ നൽകുക; ഫലം പൂർണ്ണമായും നിങ്ങളുടെ കൈയിലല്ലെന്ന് അംഗീകരിക്കുക.\n\n"
                  "- ഫലത്തെക്കുറിച്ചുള്ള ആശങ്ക എപ്പോൾ കൂടുന്നു എന്ന് ശ്രദ്ധിക്കുക.\n- അടുത്ത ചെറിയ ചുവടിലേക്ക് ശ്രദ്ധ തിരിക്കുക.\n\n"
                  f"ദേഷ്യം വരുമ്പോൾ, എന്തെങ്കിലും ചെയ്യുന്നതിന് മുമ്പ് *നിൽക്കുക*; {ANGER} എന്ന് ഗീത മുന്നറിയിപ്പ് നൽകുന്നു.\n",
    },
    "mr": {
        "summary": "होय, गीता याबद्दल थेट बोलते: पूर्ण प्रयत्न करा, पण फळाची चिंता सोडून द्या.\n\n",
        "verses": "**संबंधित श्लोक:**\n\n",
        "meaning": {"2.47": "आपला अधिकार फक्त कर्मावर आहे, त्याच्या फळावर नाही, असे कृष्ण अर्जुनाला सांगतात.",
                    "2.63": "क्रोध विवेक झाकून टाकतो आणि माणसाला विनाशाकडे नेतो, असे कृष्ण समजावतात."},
        "interp_heading": "**व्याख्या (शास्त्र नव्हे):**\n\n",
        "interp": "तुमच्या समोरच्या कामात पूर्ण लक्ष द्या; परिणाम पूर्णपणे तुमच्या हातात नाही हे स्वीकारा.\n\n"
                  "- फळाची चिंता कधी वाढते ते लक्षात घ्या.\n- पुढच्या छोट्या पावलावर लक्ष केंद्रित करा.\n\n"
                  f"राग आल्यावर, काही करण्यापूर्वी *थांबा*; {ANGER} असा इशारा गीता देते.\n",
    },
    "bn": {
        "summary": "হ্যাঁ, গীতা এ বিষয়ে সরাসরি কথা বলে: পূর্ণ চেষ্টা করুন, কিন্তু ফলের দুশ্চিন্তা ছেড়ে দিন।\n\n",
        "verses": "**সংশ্লিষ্ট শ্লোক:**\n\n",
        "meaning": {"2.47": "কৃষ্ণ অর্জুনকে বলেন, আমাদের অধিকার কেবল কর্মে, তার ফলে নয়।",
                    "2.63": "কৃষ্ণ ব্যাখ্যা করেন যে ক্রোধ বিচারবুদ্ধিকে ঢেকে দেয় এবং মানুষকে বিনাশের দিকে নিয়ে যায়।"},
        "interp_heading": "**ব্যাখ্যা (শাস্ত্র নয়):**\n\n",
        "interp": "আপনার সামনের কাজে পূর্ণ মনোযোগ দিন; ফল পুরোপুরি আপনার হাতে নেই, এটা মেনে নিন।\n\n"
                  "- লক্ষ্য করুন কখন ফলের দুশ্চিন্তা বেড়ে যায়।\n- পরের ছোট পদক্ষেপে মনোযোগ ফেরান।\n\n"
                  f"রাগ এলে, কিছু করার আগে *থামুন*; গীতা সতর্ক করে: {ANGER}।\n",
    },
    "gu": {
        "summary": "હા, ગીતા આ વિશે સીધી વાત કરે છે: પૂરો પ્રયત્ન કરો, પણ પરિણામની ચિંતા છોડી દો.\n\n",
        "verses": "**સંબંધિત શ્લોકો:**\n\n",
        "meaning": {"2.47": "કૃષ્ણ અર્જુનને કહે છે કે આપણો અધિકાર ફક્ત કર્મ પર છે, તેના ફળ પર નહીં.",
                    "2.63": "કૃષ્ણ સમજાવે છે કે ક્રોધ વિવેકને ઢાંકી દે છે અને માણસને વિનાશ તરફ લઈ જાય છે."},
        "interp_heading": "**અર્થઘટન (શાસ્ત્ર નહીં):**\n\n",
        "interp": "તમારી સામેના કામમાં પૂરું ધ્યાન આપો; પરિણામ સંપૂર્ણપણે તમારા હાથમાં નથી એ સ્વીકારો.\n\n"
                  "- ફળની ચિંતા ક્યારે વધે છે તે ધ્યાનમાં લો.\n- આગળના નાના પગલા પર ધ્યાન આપો.\n\n"
                  f"ગુસ્સો આવે ત્યારે, કંઈ કરતાં પહેલાં *થોભો*; ગીતા ચેતવે છે: {ANGER}.\n",
    },
}


def main():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    verses = {}
    for vid in VERSES:
        row = con.execute(
            "SELECT id, chapter, verse, speaker, addressee, sanskrit, transliteration, translation, translator "
            "FROM verses WHERE id = ?", (vid,)).fetchone()
        vid, ch, vs, speaker, addressee, sanskrit, iast, translation, translator = row
        verses[vid] = {
            "id": vid, "chapter": ch, "verse": vs, "speaker": speaker, "addressee": addressee,
            "sanskrit": sanskrit, "iast": iast, "translation": translation, "translator": translator,
            "user_script": {lang: {"script": scheme, "text": sanscript.transliterate(sanskrit, sanscript.DEVANAGARI, scheme)}
                            for lang, scheme in USER_SCRIPT.items()},
        }
    assert set(PROSE) == {lang["code"] for lang in LANGS}
    out = {"_note": "Generated by gen_fixtures.py. Verse fields verbatim from data/gita.sqlite; prose is mock text.",
           "languages": LANGS, "verses": verses, "prose": PROSE}
    (HERE / "fixtures.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print("wrote", HERE / "fixtures.json")


if __name__ == "__main__":
    main()
