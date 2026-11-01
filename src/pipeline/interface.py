"""Server <-> answer pipeline boundary (docs/CONTRACT.md section 9).

Owned by the main session. The server shell imports only these types and
`pipeline.create_pipeline`; the pipeline slice implements `AnswerPipeline`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Literal, Protocol, Union

LANGUAGES: tuple[str, ...] = ("en", "hi", "ta", "te", "kn", "ml", "mr", "bn", "gu")

# Language code -> indic_transliteration scheme for VerseCard.user_script (None: no user_script).
USER_SCRIPT: dict[str, str | None] = {
    "en": None, "hi": None, "mr": None,
    "ta": "tamil", "te": "telugu", "kn": "kannada", "ml": "malayalam", "bn": "bengali", "gu": "gujarati",
}

AGE_RANGES = ("under_18", "18_24", "25_34", "35_44", "45_54", "55_64", "65_plus")
LIFE_STAGES = ("student", "working", "homemaker", "parent", "retired", "other")
ANSWER_LENGTHS = ("short", "medium", "detailed")

Stage = Literal["understanding", "searching", "reading", "writing", "checking"]
Section = Literal["summary", "verses", "interpretation", "other"]
ErrorCode = Literal["pipeline_failed", "service_unavailable", "timeout"]


@dataclass(frozen=True)
class Profile:
    language: str = "en"
    name: str | None = None
    age_range: str | None = None
    occupation: str | None = None
    life_stage: str | None = None
    answer_length: str | None = None  # None means "medium"
    about_me: str | None = None


@dataclass(frozen=True)
class Turn:
    """One past exchange: the user's question and the validated placeholder answer."""
    question: str
    answer_placeholder: str


@dataclass(frozen=True)
class AnswerRequest:
    question: str
    profile: Profile
    history: list[Turn] = field(default_factory=list)  # oldest first, <= HISTORY_TURNS
    request_id: str | None = None  # for log correlation only


# ------------------------------------------------------------------ events

@dataclass(frozen=True)
class Status:
    stage: Stage
    detail: str | None = None


@dataclass(frozen=True)
class TextDelta:
    section: Section
    text: str  # non-empty


@dataclass(frozen=True)
class VerseCardEvent:
    card: dict[str, Any]  # VerseCard (CONTRACT section 6)


@dataclass(frozen=True)
class Done:
    answer_placeholder: str
    blocks: list[dict[str, Any]]  # AnswerBlock dicts (CONTRACT section 4.4)
    cited: list[str]
    text: str  # plain text for read-aloud
    language: str
    metrics: dict[str, Any]


@dataclass(frozen=True)
class PipelineError:
    code: ErrorCode
    message: str  # user-safe
    internal: str = ""  # for logs only; never sent to the app
    metrics: dict[str, Any] = field(default_factory=dict)


PipelineEvent = Union[Status, TextDelta, VerseCardEvent, Done, PipelineError]


class AnswerPipeline(Protocol):
    def stream(self, request: AnswerRequest) -> Iterator[PipelineEvent]:
        """Yield Status*, then TextDelta/VerseCardEvent in reading order, then exactly one Done
        or PipelineError as the last event. Must not raise for model/tool/validation problems."""
        ...

# Optional: an implementation may also define `ready() -> bool`, a cheap check without network
# calls (e.g. API key present). The server answers 503 service_unavailable before opening the
# stream, without counting the question, when it returns False (CONTRACT section 4.5).
