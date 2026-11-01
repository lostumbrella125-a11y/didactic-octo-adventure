"""Writes docs/schemas/examples/*.json from real stored verse data (run from repo root).
Verse text is copied from data/gita.sqlite; user_script is a deterministic indic_transliteration."""

import json
import sqlite3
from pathlib import Path

from indic_transliteration import sanscript

out = Path("docs/schemas/examples")
out.mkdir(parents=True, exist_ok=True)
con = sqlite3.connect("file:data/gita.sqlite?mode=ro", uri=True)
r = con.execute(
    "SELECT id,chapter,verse,speaker,addressee,sanskrit,transliteration,translation,translator FROM verses WHERE id='2.47'"
).fetchone()
TS = "2026-11-01T18:30:00Z"
RESET = "2026-11-02T00:00:00Z"
card = {
    "id": r[0],
    "chapter": r[1],
    "verse": r[2],
    "speaker": r[3],
    "addressee": r[4],
    "sanskrit": r[5],
    "iast": r[6],
    "user_script": {"script": "tamil", "text": sanscript.transliterate(r[5], sanscript.DEVANAGARI, sanscript.TAMIL)},
    "translation": r[7],
    "translator": r[8],
    "meaning": "செயலில் மட்டுமே உனக்கு உரிமை, அதன் பலனில் அல்ல என்று கிருஷ்ணர் கூறுகிறார்.",
    "meaning_language": "ta",
}
answer = {
    "blocks": [
        {"type": "text", "section": "summary", "markdown": "ஆம், கீதை இதை நேரடியாகப் பேசுகிறது.\n\n"},
        {"type": "text", "section": "verses", "markdown": "**தொடர்புடைய வசனங்கள்:**\n\n"},
        {"type": "verse", "card": card},
        {
            "type": "text",
            "section": "interpretation",
            "markdown": "**விளக்கம் (வேதவாக்கு அல்ல):**\n\nஉங்கள் முழு முயற்சியையும் செய்யுங்கள்; முடிவைப் பற்றிய கவலை உங்களைத் தடுக்க வேண்டாம்.\n",
        },
    ],
    "cited": ["2.47"],
    "language": "ta",
}
profile = {
    "language": "ta",
    "name": "Meena",
    "age_range": "35_44",
    "occupation": "Teacher",
    "life_stage": "parent",
    "answer_length": "short",
    "about_me": "I teach primary school and look after my parents.",
    "updated_at": TS,
}
usage = {"questions_today": 4, "daily_limit": 30, "resets_at": RESET}
user = {"id": "u_6f1c", "email": "meena@example.com", "created_at": TS, "profile": profile, "usage": usage}
umsg = {
    "id": "m_01",
    "role": "user",
    "created_at": TS,
    "text": "வேலையின் பலனைப் பற்றி கவலைப்படுவது எப்படி நிறுத்துவது?",
    "language": "ta",
    "answer": None,
    "feedback": None,
    "error": None,
}
amsg = {
    "id": "m_02",
    "role": "assistant",
    "created_at": TS,
    "text": "ஆம், கீதை இதை நேரடியாகப் பேசுகிறது. ...",
    "language": "ta",
    "answer": answer,
    "feedback": {"rating": "up", "comment": None},
    "error": None,
}
summary = {
    "id": "c_01",
    "title": umsg["text"][:80],
    "created_at": TS,
    "updated_at": TS,
    "message_count": 2,
    "last_message_preview": "ஆம், கீதை இதை நேரடியாகப் பேசுகிறது.",
}
langs = [
    ("en", "English", "English", "latn", "en-IN"),
    ("hi", "Hindi", "हिन्दी", "deva", "hi-IN"),
    ("ta", "Tamil", "தமிழ்", "taml", "ta-IN"),
    ("te", "Telugu", "తెలుగు", "telu", "te-IN"),
    ("kn", "Kannada", "ಕನ್ನಡ", "knda", "kn-IN"),
    ("ml", "Malayalam", "മലയാളം", "mlym", "ml-IN"),
    ("mr", "Marathi", "मराठी", "deva", "mr-IN"),
    ("bn", "Bengali", "বাংলা", "beng", "bn-IN"),
    ("gu", "Gujarati", "ગુજરાતી", "gujr", "gu-IN"),
]
ex = {
    "Error": {
        "error": {
            "code": "rate_limited",
            "message": "Daily question limit reached.",
            "details": {"limit": 30, "resets_at": RESET},
        }
    },
    "Health": {"status": "ok", "version": "1.0.0", "checks": {"users_db": "ok", "verses_db": "ok", "verses": 700}},
    "LanguagesResponse": {
        "languages": [dict(zip(["code", "english_name", "native_name", "script", "locale"], lang, strict=False)) for lang in langs]
    },
    "SignupRequest": {"email": "meena@example.com", "password": "correct horse battery", "language": "ta"},
    "LoginRequest": {"email": "meena@example.com", "password": "correct horse battery"},
    "Profile": profile,
    "ProfileUpdate": {"answer_length": "detailed", "occupation": None},
    "User": user,
    "AuthResponse": {"token": "eyJhbGciOiJIUzI1NiJ9.e30.sig", "user": user},
    "VerseCard": card,
    "Answer": answer,
    "Message": amsg,
    "ConversationSummary": summary,
    "ConversationList": {"conversations": [summary], "next_before": None},
    "Conversation": {**summary, "messages": [umsg, amsg]},
    "AskRequest": {"question": "What does 2.47 say?", "conversation_id": None},
    "FeedbackRequest": {"rating": "down", "comment": "Too long"},
    "FeedbackResponse": {"message_id": "m_02", "rating": "down", "comment": "Too long"},
    "SseMeta": {"conversation_id": "c_01", "user_message_id": "m_01", "message_id": "m_02", "language": "ta"},
    "SseStatus": {"stage": "searching", "detail": None},
    "SseText": {"section": "interpretation", "delta": "உங்கள் முழு முயற்சியையும் செய்யுங்கள்; "},
    "SseVerse": {"card": card},
    "SseDone": {"message_id": "m_02", "answer": answer, "text": amsg["text"], "usage": usage},
    "SseError": {
        "code": "pipeline_failed",
        "message": "Sorry, something went wrong while answering. Please try again.",
    },
}
for k, v in ex.items():
    (out / f"{k}.json").write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n")
# A full SSE stream, as the server sends it
events = [
    ("meta", ex["SseMeta"]),
    ("status", {"stage": "understanding", "detail": None}),
    ("status", ex["SseStatus"]),
    ("status", {"stage": "reading", "detail": "2.47"}),
    ("status", {"stage": "writing", "detail": None}),
    ("status", {"stage": "checking", "detail": None}),
]
for b in answer["blocks"]:
    events.append(
        ("verse", {"card": b["card"]})
        if b["type"] == "verse"
        else ("text", {"section": b["section"], "delta": b["markdown"]})
    )
events.append(("done", ex["SseDone"]))
(out / "sse_stream.txt").write_text(
    "".join(
        f"id: {i + 1}\nevent: {e}\ndata: {json.dumps(d, ensure_ascii=False)}\n\n" for i, (e, d) in enumerate(events)
    )
)
print("wrote", len(ex), "examples + sse_stream.txt")
