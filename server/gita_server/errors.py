"""Contract Error responses (CONTRACT section 3.1)."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("gita.server")

MESSAGES = {
    "invalid_request": "The request is not valid.",
    "unauthorized": "Please sign in again.",
    "invalid_credentials": "Wrong email or password.",
    "not_found": "Not found.",
    "email_taken": "An account with this email already exists.",
    "rate_limited": "Daily question limit reached.",
    "server_error": "Something went wrong. Please try again.",
    "service_unavailable": "The service is unavailable right now. Please try again later.",
}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str | None = None,
                 details: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message or MESSAGES[code]
        self.details = details
        self.headers = headers or {}


def error_body(code: str, message: str | None = None, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message or MESSAGES[code], "details": details}}


def error_response(status: int, code: str, message: str | None = None, details: dict[str, Any] | None = None,
                   headers: dict[str, str] | None = None, request: Request | None = None) -> JSONResponse:
    h = dict(headers or {})
    rid = getattr(request.state, "request_id", None) if request is not None else None
    if rid:
        h["X-Request-Id"] = rid
    return JSONResponse(error_body(code, message, details), status_code=status, headers=h)


def error_bytes(code: str, message: str | None = None, details: dict[str, Any] | None = None) -> bytes:
    return json.dumps(error_body(code, message, details), ensure_ascii=False).encode()


def fields_from_errors(errors: list[Any]) -> dict[str, str]:
    """Pydantic/FastAPI error list -> {field: reason}. Never includes input values."""
    out: dict[str, str] = {}
    for err in errors:
        loc = [str(p) for p in err.get("loc", ()) if p not in ("body",)]
        key = ".".join(loc) or "body"
        msg = str(err.get("msg", "invalid value"))
        if err.get("type") == "missing":
            msg = "Field required"
        elif err.get("type") == "string_pattern_mismatch":
            msg = "Invalid format"
        elif err.get("type") == "json_invalid":
            key, msg = "body", "Invalid JSON"
        out.setdefault(key, msg[:200])
    return out


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> Response:
        return error_response(exc.status, exc.code, exc.message, exc.details, exc.headers, request)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> Response:
        return error_response(400, "invalid_request", None, {"fields": fields_from_errors(list(exc.errors()))},
                              request=request)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> Response:
        headers = {k: v for k, v in (exc.headers or {}).items() if k.lower() == "allow"}
        if exc.status_code == 404:
            return error_response(404, "not_found", request=request)
        if exc.status_code == 405:
            return error_response(405, "invalid_request", "Method not allowed.", headers=headers, request=request)
        if exc.status_code == 413:
            return error_response(413, "invalid_request", "Request body is too large.", request=request)
        if exc.status_code == 401:
            return error_response(401, "unauthorized", request=request)
        if 400 <= exc.status_code < 500:
            return error_response(exc.status_code, "invalid_request", request=request)
        return error_response(500, "server_error", request=request)
