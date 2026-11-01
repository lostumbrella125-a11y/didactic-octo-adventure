"""Shared helpers for tests/eval_ml: verse cards from the DB, synthetic answers, a fake API server."""
from __future__ import annotations

import importlib.util
import json
import re
import sqlite3
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "eval"
ML = EVAL / "multilingual"
GITA_DB = ROOT / "data" / "gita.sqlite"
for p in (str(ML), str(EVAL), str(ROOT / "docs" / "schemas"), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

LANG_CODES = ("hi", "hi-Latn", "ta", "te", "kn", "ml", "mr", "bn", "gu")


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def verses() -> dict[str, dict]:
    con = sqlite3.connect(f"file:{GITA_DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return {r["id"]: dict(r) for r in con.execute("SELECT * FROM verses")}
    finally:
        con.close()


USER_SCRIPT = {"en": None, "hi": None, "mr": None, "ta": "tamil", "te": "telugu", "kn": "kannada",
               "ml": "malayalam", "bn": "bengali", "gu": "gujarati"}


def card(vid: str, lang: str, meaning: str | None, vs: dict | None = None) -> dict:
    from indic_transliteration import sanscript
    v = (vs or verses())[vid]
    scheme = USER_SCRIPT[lang]
    return {"id": vid, "chapter": v["chapter"], "verse": v["verse"], "speaker": v["speaker"],
            "addressee": v["addressee"], "sanskrit": v["sanskrit"], "iast": v["transliteration"],
            "user_script": ({"script": scheme, "text": sanscript.transliterate(v["sanskrit"], sanscript.DEVANAGARI,
                                                                               scheme)} if scheme else None),
            "translation": v["translation"], "translator": v["translator"],
            "meaning": meaning, "meaning_language": lang if meaning else None}


# Synthetic answer prose per eval language (written for these tests; not scripture).
PROSE = {
    "en": {"summary": "Yes, the Gita addresses this directly.",
           "heading": "**Relevant verses:**",
           "interp": "**Interpretation (not scripture):**\n\nWhen anger comes, pause and notice your breath; "
                     "Krishna shows that desire is the root of anger, and that a calm mind sees more clearly.",
           "meaning": "This verse explains how anger grows out of desire and attachment."},
    "hi": {"summary": "हाँ, गीता इस विषय पर सीधे बात करती है।",
           "heading": "**संबंधित श्लोक:**",
           "interp": "**व्याख्या (शास्त्र नहीं):**\n\nजब क्रोध आए तो थोड़ा रुककर अपनी साँस पर ध्यान दें; "
                     "कृष्ण बताते हैं कि इच्छा ही क्रोध की जड़ है और शांत मन ज़्यादा साफ़ देखता है।",
           "meaning": "यह श्लोक बताता है कि इच्छा से क्रोध कैसे पैदा होता है।"},
    "mr": {"summary": "होय, गीता या विषयावर थेट बोलते.",
           "heading": "**संबंधित श्लोक:**",
           "interp": "**स्पष्टीकरण (शास्त्र नाही):**\n\nराग आला की थोडे थांबा आणि श्वासाकडे लक्ष द्या; "
                     "इच्छा हेच रागाचे मूळ आहे आणि शांत मनाला जास्त स्पष्ट दिसते, असे कृष्ण सांगतात.",
           "meaning": "हा श्लोक इच्छेतून राग कसा निर्माण होतो हे सांगतो."},
    "hi-Latn": {"summary": "Haan, Gita is vishay par seedhe baat karti hai.",
                "heading": "**Sambandhit shlok:**",
                "interp": "**Vyakhya (shastra nahi):**\n\nJab gussa aaye to thoda rukkar apni saans par dhyan "
                          "dein; Krishna batate hain ki ichha hi krodh ki jad hai aur shaant mann zyada saaf "
                          "dekhta hai.",
                "meaning": "Yeh shlok batata hai ki ichha se krodh kaise paida hota hai."},
    "ta": {"summary": "ஆம், கீதை இந்த விஷயத்தை நேரடியாகப் பேசுகிறது.",
           "heading": "**தொடர்புடைய வசனங்கள்:**",
           "interp": "**விளக்கம் (வேதவாக்கு அல்ல):**\n\nகோபம் வரும்போது சற்று நிதானித்து மூச்சைக் கவனியுங்கள்; "
                     "ஆசையே கோபத்தின் வேர் என்றும் அமைதியான மனம் தெளிவாகப் பார்க்கும் என்றும் கிருஷ்ணர் காட்டுகிறார்.",
           "meaning": "இந்த வசனம் ஆசையிலிருந்து கோபம் எப்படிப் பிறக்கிறது என்று விளக்குகிறது."},
    "te": {"summary": "అవును, గీత ఈ విషయం గురించి నేరుగా మాట్లాడుతుంది.",
           "heading": "**సంబంధిత శ్లోకాలు:**",
           "interp": "**వివరణ (శాస్త్రం కాదు):**\n\nకోపం వచ్చినప్పుడు కొంచెం ఆగి, శ్వాసను గమనించండి; "
                     "కోరికే కోపానికి మూలమని, ప్రశాంతమైన మనస్సు స్పష్టంగా చూస్తుందని కృష్ణుడు చూపిస్తాడు.",
           "meaning": "ఈ శ్లోకం కోరిక నుండి కోపం ఎలా పుడుతుందో వివరిస్తుంది."},
    "kn": {"summary": "ಹೌದು, ಗೀತೆ ಈ ವಿಷಯದ ಬಗ್ಗೆ ನೇರವಾಗಿ ಮಾತನಾಡುತ್ತದೆ.",
           "heading": "**ಸಂಬಂಧಿತ ಶ್ಲೋಕಗಳು:**",
           "interp": "**ವ್ಯಾಖ್ಯಾನ (ಶಾಸ್ತ್ರವಲ್ಲ):**\n\nಕೋಪ ಬಂದಾಗ ಸ್ವಲ್ಪ ನಿಲ್ಲಿಸಿ ಉಸಿರನ್ನು ಗಮನಿಸಿ; "
                     "ಆಸೆಯೇ ಕೋಪದ ಬೇರು ಮತ್ತು ಶಾಂತ ಮನಸ್ಸು ಸ್ಪಷ್ಟವಾಗಿ ನೋಡುತ್ತದೆ ಎಂದು ಕೃಷ್ಣ ತೋರಿಸುತ್ತಾನೆ.",
           "meaning": "ಈ ಶ್ಲೋಕ ಆಸೆಯಿಂದ ಕೋಪ ಹೇಗೆ ಹುಟ್ಟುತ್ತದೆ ಎಂದು ವಿವರಿಸುತ್ತದೆ."},
    "ml": {"summary": "അതെ, ഗീത ഈ വിഷയത്തെക്കുറിച്ച് നേരിട്ട് സംസാരിക്കുന്നു.",
           "heading": "**ബന്ധപ്പെട്ട ശ്ലോകങ്ങൾ:**",
           "interp": "**വ്യാഖ്യാനം (വേദവാക്യമല്ല):**\n\nകോപം വരുമ്പോൾ അല്പം നിർത്തി ശ്വാസം ശ്രദ്ധിക്കുക; "
                     "ആഗ്രഹമാണ് കോപത്തിന്റെ വേര് എന്നും ശാന്തമായ മനസ്സ് വ്യക്തമായി കാണുമെന്നും കൃഷ്ണൻ കാണിക്കുന്നു.",
           "meaning": "ഈ ശ്ലോകം ആഗ്രഹത്തിൽ നിന്ന് കോപം എങ്ങനെ ഉണ്ടാകുന്നു എന്ന് വിശദീകരിക്കുന്നു."},
    "bn": {"summary": "হ্যাঁ, গীতা এই বিষয়ে সরাসরি কথা বলে।",
           "heading": "**সম্পর্কিত শ্লোক:**",
           "interp": "**ব্যাখ্যা (শাস্ত্র নয়):**\n\nরাগ এলে একটু থেমে শ্বাসের দিকে মন দিন; "
                     "কৃষ্ণ দেখান যে কামনাই রাগের মূল আর শান্ত মন আরও পরিষ্কার দেখে।",
           "meaning": "এই শ্লোকটি ব্যাখ্যা করে কামনা থেকে কীভাবে রাগ জন্মায়।"},
    "gu": {"summary": "હા, ગીતા આ વિષય પર સીધી વાત કરે છે.",
           "heading": "**સંબંધિત શ્લોકો:**",
           "interp": "**અર્થઘટન (શાસ્ત્ર નહીં):**\n\nગુસ્સો આવે ત્યારે થોડું થોભીને શ્વાસ પર ધ્યાન આપો; "
                     "કૃષ્ણ બતાવે છે કે ઇચ્છા જ ક્રોધનું મૂળ છે અને શાંત મન વધુ સ્પષ્ટ જુએ છે.",
           "meaning": "આ શ્લોક સમજાવે છે કે ઇચ્છામાંથી ક્રોધ કેવી રીતે જન્મે છે."},
}


def api_lang(code: str) -> str:
    return "hi" if code == "hi-Latn" else code


def answer_blocks(code: str, cite: list[str], vs: dict, *, prose_lang: str | None = None,
                  quote: tuple[str, str] | None = None) -> list[dict]:
    """Contract-shaped blocks: summary, heading, one card per cited id, interpretation."""
    p = PROSE[prose_lang or code]
    lang = api_lang(code)
    blocks = [{"type": "text", "section": "summary", "markdown": p["summary"] + "\n\n"}]
    if cite:
        blocks.append({"type": "text", "section": "verses", "markdown": p["heading"] + "\n\n"})
        for vid in cite:
            c = card(vid, lang, p["meaning"], vs)
            blocks.append({"type": "verse", "card": c})
    interp = p["interp"]
    if quote:
        interp += f" “{quote[1]}” ({quote[0]})"
    blocks.append({"type": "text", "section": "interpretation", "markdown": interp + "\n"})
    return blocks


def result_question(qid: str, qtype: str, code: str, blocks: list[dict], vs: dict, api_run) -> dict:
    rb = {"error": None, "blocks": blocks, "answer_language": api_lang(code),
          "cited_ids_api": [b["card"]["id"] for b in blocks if b["type"] == "verse"],
          "timing": {"first_status_s": 0.01, "first_text_s": 1.0, "done_s": 2.0, "total_s": 2.0}}
    api_run.finish_run_b(rb, vs, None)
    return {"id": qid, "type": qtype, "question": f"q {qid}", "language": api_lang(code), "eval_language": code,
            "run_a": {"top10": []}, "run_b": rb}


# ------------------------------------------------------------------ fake API server
def sse(events: list[tuple[str, dict]]) -> bytes:
    out = []
    for i, (ev, data) in enumerate(events, 1):
        if i == 3:
            out.append(": ping\n\n")
        out.append(f"id: {i}\nevent: {ev}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n")
    return "".join(out).encode()


class FakeApi:
    """Stdlib HTTP server following CONTRACT sections 4.2-4.5 and 5, with a per-user daily limit.

    Questions containing "fail" get an SSE error event; others get a fixed answer citing
    `self.cite` (default 2.62, 2.63) with an inline quote from 2.63's stored translation.
    If `users_db` is given, an answer_logs row is written per answer (CONTRACT section 8)."""

    def __init__(self, daily_limit: int = 30, users_db: Path | None = None, cite=("2.62", "2.63")):
        self.daily_limit, self.users_db, self.cite = daily_limit, users_db, list(cite)
        self.vs = verses()
        self.users: dict[str, dict] = {}   # token -> user
        self.lock = threading.Lock()
        self.asks = 0
        if users_db:
            con = sqlite3.connect(users_db)
            con.execute("CREATE TABLE answer_logs (request_id TEXT, user_id TEXT, conversation_id TEXT, "
                        "message_id TEXT, language TEXT, started_at TEXT, seconds REAL, model TEXT, tokens TEXT, "
                        "cost_usd REAL, tool_calls TEXT, tool_rounds INTEGER, direct_lookup INTEGER, "
                        "attempts INTEGER, redacted INTEGER, cited TEXT, outcome TEXT)")
            con.commit()
            con.close()
        fake = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _json(self, status, obj):
                body = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _err(self, status, code, msg):
                self._json(status, {"error": {"code": code, "message": msg, "details": None}})

            def _body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}")

            def _user(self):
                auth = self.headers.get("Authorization", "")
                return fake.users.get(auth[7:]) if auth.startswith("Bearer ") else None

            def do_POST(self):
                body = self._body()
                if self.path == "/v1/auth/signup":
                    with fake.lock:
                        if any(u["email"] == body["email"] for u in fake.users.values()):
                            return self._err(409, "email_taken", "Email taken.")
                        tok = uuid.uuid4().hex
                        u = {"id": "u_" + uuid.uuid4().hex[:8], "email": body["email"], "password": body["password"],
                             "language": body.get("language") or "en", "asked": 0, "token": tok}
                        fake.users[tok] = u
                    return self._json(201, fake.auth(u))
                if self.path == "/v1/auth/login":
                    for u in fake.users.values():
                        if u["email"] == body.get("email") and u["password"] == body.get("password"):
                            return self._json(200, fake.auth(u))
                    return self._err(401, "invalid_credentials", "Wrong email or password.")
                if self.path == "/v1/ask":
                    u = self._user()
                    if not u:
                        return self._err(401, "unauthorized", "Unauthorized.")
                    with fake.lock:
                        if u["asked"] >= fake.daily_limit:
                            return self._err(429, "rate_limited", "Daily question limit reached.")
                        u["asked"] += 1
                        fake.asks += 1
                    payload = fake.stream(u, body["question"])
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("X-Accel-Buffering", "no")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(payload)
                    self.wfile.flush()
                    self.close_connection = True
                    return None
                return self._err(404, "not_found", "Not found.")

            def do_PUT(self):
                body = self._body()
                u = self._user()
                if not u:
                    return self._err(401, "unauthorized", "Unauthorized.")
                if self.path == "/v1/profile":
                    u["language"] = body.get("language", u["language"])
                    return self._json(200, fake.profile(u))
                return self._err(404, "not_found", "Not found.")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()

    def profile(self, u):
        return {"language": u["language"], "name": None, "age_range": None, "occupation": None, "life_stage": None,
                "answer_length": None, "about_me": None, "updated_at": "2026-11-01T00:00:00Z"}

    def usage(self, u):
        return {"questions_today": u["asked"], "daily_limit": self.daily_limit, "resets_at": "2026-11-02T00:00:00Z"}

    def auth(self, u):
        return {"token": u["token"], "user": {"id": u["id"], "email": u["email"], "created_at": "2026-11-01T00:00:00Z",
                                              "profile": self.profile(u), "usage": self.usage(u)}}

    def stream(self, u, question: str) -> bytes:
        lang = u["language"]
        code = lang if lang in PROSE else "en"
        conv, umid, mid = "c_" + uuid.uuid4().hex[:8], "m_" + uuid.uuid4().hex[:8], "m_" + uuid.uuid4().hex[:8]
        evs = [("meta", {"conversation_id": conv, "user_message_id": umid, "message_id": mid, "language": lang}),
               ("status", {"stage": "understanding", "detail": None}),
               ("status", {"stage": "searching", "detail": None})]
        if "fail" in question:
            evs.append(("error", {"code": "pipeline_failed",
                                  "message": "Sorry, something went wrong while answering. Please try again."}))
            return sse(evs)
        quote_text = re.split(r"[;,]", self.vs["2.63"]["translation"])[0]
        blocks = answer_blocks(code, self.cite, self.vs, quote=("2.63", quote_text))
        for b in blocks:
            if b["type"] == "verse":
                evs.append(("verse", {"card": b["card"]}))
                continue
            md = b["markdown"]
            cut = max(1, len(md) // 2)
            for part in (md[:cut], md[cut:]):
                if part:
                    evs.append(("text", {"section": b["section"], "delta": part}))
        cited = [b["card"]["id"] for b in blocks if b["type"] == "verse"]
        evs.append(("done", {"message_id": mid, "answer": {"blocks": blocks, "cited": cited, "language": lang},
                             "text": "plain text", "usage": self.usage(u)}))
        if self.users_db:
            con = sqlite3.connect(self.users_db)
            con.execute("INSERT INTO answer_logs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        ("r_1", u["id"], conv, mid, lang, "2026-11-01T00:00:00Z", 3.5, "claude-opus-5-5",
                         json.dumps({"input": 100, "output": 50, "cache_read": 1000, "cache_creation": 10}),
                         0.0425, json.dumps(["hybrid_search", "get_verse"]), 2, 0, 1, 0, json.dumps(cited), "ok"))
            con.commit()
            con.close()
        return sse(evs)
