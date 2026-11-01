"""Generates contract.schema.json (kept in Python so the $defs stay consistent). Run from repo root:
    python3 docs/schemas/gen_schema.py
"""
import json
from pathlib import Path

LANGS = ["en", "hi", "ta", "te", "kn", "ml", "mr", "bn", "gu"]
SCRIPTS = ["tamil", "telugu", "kannada", "malayalam", "bengali", "gujarati"]
TS = {"type": "string", "format": "date-time"}
NS = {"type": ["string", "null"]}

def obj(props, required=None, extra=False):
    return {"type": "object", "properties": props,
            "required": list(props) if required is None else required,
            "additionalProperties": extra}

def ref(n): return {"$ref": f"#/$defs/{n}"}
def nullable(n): return {"anyOf": [ref(n), {"type": "null"}]}

D = {}
D["LanguageCode"] = {"type": "string", "enum": LANGS}
D["Error"] = obj({"error": obj({"code": {"type": "string", "enum": [
    "invalid_request", "unauthorized", "invalid_credentials", "not_found", "email_taken",
    "rate_limited", "server_error", "service_unavailable"]},
    "message": {"type": "string", "minLength": 1},
    "details": {"type": ["object", "null"]}})})
D["Health"] = obj({"status": {"enum": ["ok", "error"]}, "version": {"type": "string"},
                   "checks": obj({"users_db": {"enum": ["ok", "error"]},
                                  "verses_db": {"enum": ["ok", "error"]},
                                  "verses": {"type": "integer"}}, extra=True)})
D["Language"] = obj({"code": ref("LanguageCode"), "english_name": {"type": "string"},
                     "native_name": {"type": "string"},
                     "script": {"enum": ["latn", "deva", "taml", "telu", "knda", "mlym", "beng", "gujr"]},
                     "locale": {"type": "string", "pattern": "^[a-z]{2}-[A-Z]{2}$"}})
D["LanguagesResponse"] = obj({"languages": {"type": "array", "items": ref("Language"),
                                            "minItems": 9, "maxItems": 9}})
REQUESTS = ["SignupRequest", "LoginRequest", "ProfileUpdate", "AskRequest", "FeedbackRequest"]
D["SignupRequest"] = obj({"email": {"type": "string", "maxLength": 254},
                          "password": {"type": "string", "minLength": 8, "maxLength": 128},
                          "language": ref("LanguageCode")}, required=["email", "password"])
D["LoginRequest"] = obj({"email": {"type": "string"}, "password": {"type": "string"}})
AGE = ["under_18", "18_24", "25_34", "35_44", "45_54", "55_64", "65_plus"]
STAGE = ["student", "working", "homemaker", "parent", "retired", "other"]
LEN = ["short", "medium", "detailed"]
def enum_or_null(vals): return {"enum": vals + [None]}
D["Profile"] = obj({"language": ref("LanguageCode"),
                    "name": {"type": ["string", "null"], "minLength": 1, "maxLength": 60},
                    "age_range": enum_or_null(AGE),
                    "occupation": {"type": ["string", "null"], "minLength": 1, "maxLength": 80},
                    "life_stage": enum_or_null(STAGE),
                    "answer_length": enum_or_null(LEN),
                    "about_me": {"type": ["string", "null"], "maxLength": 500},
                    "updated_at": TS})
D["ProfileUpdate"] = obj({"language": ref("LanguageCode"),
                          "name": {"type": ["string", "null"], "maxLength": 60},
                          "age_range": enum_or_null(AGE),
                          "occupation": {"type": ["string", "null"], "maxLength": 80},
                          "life_stage": enum_or_null(STAGE),
                          "answer_length": enum_or_null(LEN),
                          "about_me": {"type": ["string", "null"], "maxLength": 500}}, required=[])
D["Usage"] = obj({"questions_today": {"type": "integer", "minimum": 0},
                  "daily_limit": {"type": "integer", "minimum": 1}, "resets_at": TS})
D["User"] = obj({"id": {"type": "string"}, "email": {"type": "string"}, "created_at": TS,
                 "profile": ref("Profile"), "usage": ref("Usage")})
D["AuthResponse"] = obj({"token": {"type": "string", "minLength": 10}, "user": ref("User")})
D["VerseCard"] = obj({
    "id": {"type": "string", "pattern": r"^\d{1,2}\.\d{1,2}$"},
    "chapter": {"type": "integer", "minimum": 1, "maximum": 18},
    "verse": {"type": "integer", "minimum": 1, "maximum": 78},
    "speaker": {"enum": ["Krishna", "Arjuna", "Sanjaya", "Dhritarashtra"]},
    "addressee": {"enum": ["Krishna", "Arjuna", "Sanjaya", "Dhritarashtra"]},
    "sanskrit": {"type": "string", "minLength": 1},
    "iast": {"type": "string", "minLength": 1},
    "user_script": {"anyOf": [obj({"script": {"enum": SCRIPTS},
                                   "text": {"type": "string", "minLength": 1}}), {"type": "null"}]},
    "translation": {"type": "string", "minLength": 1},
    "translator": {"type": "string", "minLength": 1},
    "meaning": {"type": ["string", "null"], "minLength": 1, "maxLength": 200},
    "meaning_language": {"anyOf": [ref("LanguageCode"), {"type": "null"}]}})
D["TextBlock"] = obj({"type": {"const": "text"},
                      "section": {"enum": ["summary", "verses", "interpretation", "other"]},
                      "markdown": {"type": "string"}})
D["VerseBlock"] = obj({"type": {"const": "verse"}, "card": ref("VerseCard")})
D["AnswerBlock"] = {"oneOf": [ref("TextBlock"), ref("VerseBlock")]}
D["Answer"] = obj({"blocks": {"type": "array", "items": ref("AnswerBlock"), "minItems": 1},
                   "cited": {"type": "array", "items": {"type": "string"}},
                   "language": ref("LanguageCode")})
D["Feedback"] = obj({"rating": {"enum": ["up", "down"]},
                     "comment": {"type": ["string", "null"], "maxLength": 1000}})
D["Message"] = obj({"id": {"type": "string"}, "role": {"enum": ["user", "assistant"]},
                    "created_at": TS, "text": {"type": "string"},
                    "language": ref("LanguageCode"),
                    "answer": nullable("Answer"), "feedback": nullable("Feedback"),
                    "error": NS})
SUMMARY = {"id": {"type": "string"}, "title": {"type": "string", "maxLength": 80},
           "created_at": TS, "updated_at": TS, "message_count": {"type": "integer", "minimum": 0},
           "last_message_preview": {"type": ["string", "null"], "maxLength": 140}}
D["ConversationSummary"] = obj(SUMMARY)
D["ConversationList"] = obj({"conversations": {"type": "array", "items": ref("ConversationSummary")},
                             "next_before": NS})
D["Conversation"] = obj({**SUMMARY, "messages": {"type": "array", "items": ref("Message")}})
D["AskRequest"] = obj({"question": {"type": "string", "minLength": 1, "maxLength": 1000},
                       "conversation_id": NS}, required=["question"])
D["FeedbackRequest"] = obj({"rating": {"enum": ["up", "down"]},
                            "comment": {"type": ["string", "null"], "maxLength": 1000}},
                           required=["rating"])
D["FeedbackResponse"] = obj({"message_id": {"type": "string"}, "rating": {"enum": ["up", "down"]},
                             "comment": NS})
D["SseMeta"] = obj({"conversation_id": {"type": "string"}, "user_message_id": {"type": "string"},
                    "message_id": {"type": "string"}, "language": ref("LanguageCode")})
D["SseStatus"] = obj({"stage": {"enum": ["understanding", "searching", "reading", "writing", "checking"]},
                      "detail": NS})
D["SseText"] = obj({"section": {"enum": ["summary", "verses", "interpretation", "other"]},
                    "delta": {"type": "string", "minLength": 1}})
D["SseVerse"] = obj({"card": ref("VerseCard")})
D["SseDone"] = obj({"message_id": {"type": "string"}, "answer": ref("Answer"),
                    "text": {"type": "string"}, "usage": ref("Usage")})
D["SseError"] = obj({"code": {"enum": ["pipeline_failed", "service_unavailable", "timeout"]},
                     "message": {"type": "string", "minLength": 1}})

for _n in REQUESTS:  # CONTRACT section 3: unknown request fields are ignored
    D[_n]["additionalProperties"] = True

schema = {"$schema": "https://json-schema.org/draft/2020-12/schema",
          "$id": "https://gita.local/contract.schema.json",
          "title": "Gita chatbot API contract 1.1 (see docs/CONTRACT.md)", "$defs": D}
Path(__file__).with_name("contract.schema.json").write_text(json.dumps(schema, indent=1, ensure_ascii=False) + "\n")
print("wrote", len(D), "defs")
