"""Request bodies (validated with pydantic) and the language table (CONTRACT sections 2 and 4)."""

from __future__ import annotations

import json
import re
from typing import Annotated, Any, Literal, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError
from starlette.requests import Request

from pipeline.interface import AGE_RANGES, ANSWER_LENGTHS, LANGUAGES, LIFE_STAGES

from .errors import ApiError, fields_from_errors

LANGUAGE_TABLE: list[dict[str, str]] = [
    {"code": "en", "english_name": "English", "native_name": "English", "script": "latn", "locale": "en-IN"},
    {"code": "hi", "english_name": "Hindi", "native_name": "हिन्दी", "script": "deva", "locale": "hi-IN"},
    {"code": "ta", "english_name": "Tamil", "native_name": "தமிழ்", "script": "taml", "locale": "ta-IN"},
    {"code": "te", "english_name": "Telugu", "native_name": "తెలుగు", "script": "telu", "locale": "te-IN"},
    {"code": "kn", "english_name": "Kannada", "native_name": "ಕನ್ನಡ", "script": "knda", "locale": "kn-IN"},
    {"code": "ml", "english_name": "Malayalam", "native_name": "മലയാളം", "script": "mlym", "locale": "ml-IN"},
    {"code": "mr", "english_name": "Marathi", "native_name": "मराठी", "script": "deva", "locale": "mr-IN"},
    {"code": "bn", "english_name": "Bengali", "native_name": "বাংলা", "script": "beng", "locale": "bn-IN"},
    {"code": "gu", "english_name": "Gujarati", "native_name": "ગુજરાતી", "script": "gujr", "locale": "gu-IN"},
]
assert tuple(lang["code"] for lang in LANGUAGE_TABLE) == LANGUAGES

LanguageCode = Literal["en", "hi", "ta", "te", "kn", "ml", "mr", "bn", "gu"]
AgeRange = Literal["under_18", "18_24", "25_34", "35_44", "45_54", "55_64", "65_plus"]
LifeStage = Literal["student", "working", "homemaker", "parent", "retired", "other"]
AnswerLength = Literal["short", "medium", "detailed"]
assert set(AgeRange.__args__) == set(AGE_RANGES)  # type: ignore[attr-defined]
assert set(LifeStage.__args__) == set(LIFE_STAGES)  # type: ignore[attr-defined]
assert set(AnswerLength.__args__) == set(ANSWER_LENGTHS)  # type: ignore[attr-defined]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]+$")


def _strip(v: Any) -> Any:
    return v.strip() if isinstance(v, str) else v


def _strip_or_none(v: Any) -> Any:
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


Trimmed = Annotated[str, BeforeValidator(_strip)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="ignore")


class SignupRequest(_Body):
    email: Annotated[str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
                     Field(min_length=3, max_length=254, pattern=EMAIL_RE.pattern)]
    password: Annotated[str, Field(min_length=8, max_length=128)]
    language: LanguageCode = "en"


class LoginRequest(_Body):
    email: Annotated[str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v)]
    password: str


class ProfileUpdate(_Body):
    language: LanguageCode | None = None  # None only when absent; an explicit null is rejected below
    name: Annotated[Annotated[str, Field(max_length=60)] | None, BeforeValidator(_strip_or_none)] = None
    age_range: AgeRange | None = None
    occupation: Annotated[Annotated[str, Field(max_length=80)] | None, BeforeValidator(_strip_or_none)] = None
    life_stage: LifeStage | None = None
    answer_length: AnswerLength | None = None
    about_me: Annotated[Annotated[str, Field(max_length=500)] | None, BeforeValidator(_strip_or_none)] = None


class AskRequest(_Body):
    question: Annotated[Trimmed, Field(min_length=1, max_length=1000)]
    conversation_id: str | None = None


class FeedbackRequest(_Body):
    rating: Literal["up", "down"]
    comment: Annotated[Annotated[str, Field(max_length=1000)] | None, BeforeValidator(_strip_or_none)] = None


M = TypeVar("M", bound=BaseModel)


def invalid(fields: dict[str, str]) -> ApiError:
    return ApiError(400, "invalid_request", details={"fields": fields})


async def read_body(request: Request, model: type[M]) -> M:
    """Parse and validate a JSON body -> model, or raise 400 invalid_request with details.fields."""
    raw = await request.body()
    if not raw.strip():
        raise invalid({"body": "A JSON body is required"})
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise invalid({"body": "Invalid JSON"}) from None
    if not isinstance(data, dict):
        raise invalid({"body": "Expected a JSON object"})
    try:
        obj = model.model_validate(data)
    except ValidationError as exc:
        raise invalid(fields_from_errors(list(exc.errors()))) from None
    if isinstance(obj, ProfileUpdate) and "language" in data and data["language"] is None:
        raise invalid({"language": "language can't be cleared"})
    return obj
