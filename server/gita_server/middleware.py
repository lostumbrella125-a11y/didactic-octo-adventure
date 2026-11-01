"""Pure ASGI middleware: request id + access log + last-resort 500, and the body size limit."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import error_bytes
from .logs import request_id_var

log = logging.getLogger("gita.server")
access_log = logging.getLogger("gita.access")


async def _send_json(send: Send, status: int, body: bytes, extra_headers: list[tuple[bytes, bytes]]) -> None:
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers + extra_headers})
    await send({"type": "http.response.body", "body": body})


class RequestContextMiddleware:
    """Outermost app middleware. Assigns a request id (state + contextvar + X-Request-Id header), logs one
    JSON access line per request, and turns any exception that escaped the app into a contract 500 body
    (never with exception text); the traceback goes to the log only."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        rid = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = rid
        token = request_id_var.set(rid)
        started = time.monotonic()
        status_holder: dict[str, Any] = {"status": None}
        rid_header = (b"x-request-id", rid.encode())

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                headers = [h for h in message.get("headers", []) if h[0].lower() != b"x-request-id"]
                message = {**message, "headers": headers + [rid_header]}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            log.exception("unhandled exception", extra={"request_id": rid,
                                                         "fields": {"path": scope.get("path")}})
            if status_holder["status"] is None:
                status_holder["status"] = 500
                await _send_json(send, 500, error_bytes("server_error"), [rid_header])
        finally:
            access_log.info("request", extra={"request_id": rid, "fields": {
                "method": scope.get("method"), "path": scope.get("path"), "status": status_holder["status"],
                "ms": round((time.monotonic() - started) * 1000, 1)}})
            request_id_var.reset(token)


class BodyLimitMiddleware:
    """Reject request bodies larger than `max_bytes` with 413 (contract Error body). Buffers the (small) body
    and replays it to the app."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        too_big = error_bytes("invalid_request", "Request body is too large.")
        for name, value in scope.get("headers", []):
            if name.lower() == b"content-length":
                try:
                    if int(value) > self.max_bytes:
                        await _send_json(send, 413, too_big, [])
                        return
                except ValueError:
                    await _send_json(send, 400, error_bytes("invalid_request"), [])
                    return
        chunks: list[bytes] = []
        size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body", b"")
            size += len(body)
            if size > self.max_bytes:
                await _send_json(send, 413, too_big, [])
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
