"""Failures -> PipelineError with a user-safe message (CONTRACT sections 3.1 and 5).

The message never contains exception text, provider errors, paths or stack traces; those go to
`internal` (logged by the server, never sent to the app).
"""

from __future__ import annotations

from .interface import ErrorCode, PipelineError

MESSAGES: dict[str, str] = {
    "pipeline_failed": "Sorry, something went wrong while answering. Please try again.",
    "service_unavailable": "The answer service is not available right now. Please try again later.",
    "timeout": "Sorry, the answer took too long. Please try again.",
}


class AgentFailure(RuntimeError):
    """A failure inside the pipeline with a known error code."""

    def __init__(self, code: ErrorCode, internal: str):
        super().__init__(internal)
        self.code: ErrorCode = code
        self.internal = internal


def classify(exc: BaseException) -> ErrorCode:
    if isinstance(exc, AgentFailure):
        return exc.code
    try:
        import anthropic
    except ImportError:  # pragma: no cover
        anthropic = None  # type: ignore[assignment]
    if anthropic is not None:
        if isinstance(exc, anthropic.APITimeoutError):
            return "timeout"
        if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
                            anthropic.RateLimitError, anthropic.InternalServerError,
                            anthropic.APIConnectionError, anthropic.CredentialsError)):
            return "service_unavailable"
        if isinstance(exc, anthropic.APIStatusError) and (exc.status_code >= 500 or exc.status_code == 429):
            return "service_unavailable"
    if isinstance(exc, TypeError) and "authentication" in str(exc).lower():
        return "service_unavailable"  # the SDK found no API key / credentials
    if isinstance(exc, TimeoutError):
        return "timeout"
    return "pipeline_failed"


def to_error(exc: BaseException, metrics: dict | None = None) -> PipelineError:
    code = classify(exc)
    internal = exc.internal if isinstance(exc, AgentFailure) else f"{type(exc).__name__}: {exc}"
    return PipelineError(code=code, message=MESSAGES[code], internal=internal[:4000], metrics=metrics or {})


def error(code: ErrorCode, internal: str, metrics: dict | None = None) -> PipelineError:
    return PipelineError(code=code, message=MESSAGES[code], internal=internal[:4000], metrics=metrics or {})
