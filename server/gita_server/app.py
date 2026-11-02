"""FastAPI app (CONTRACT sections 3-5 and 8).

    PYTHONPATH=src:server uvicorn gita_server.app:app --port 8000

`app` is built lazily on first access (module __getattr__), so importing this module (e.g. for
`create_app` in tests) doesn't need JWT_SECRET; uvicorn accessing `app` without a valid JWT_SECRET
fails with ConfigError, i.e. the server refuses to start.
"""


import asyncio
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from pipeline.interface import AnswerPipeline, AnswerRequest, Turn
from pipeline.interface import Profile as PipelineProfile

from . import __version__
from .ask import AskTurn
from .config import Settings
from .db import Database, count_verses, ts, ts_seconds
from .errors import ApiError, install_handlers
from .logs import setup_logging
from .middleware import BodyLimitMiddleware, RequestContextMiddleware
from .models import (
    LANGUAGE_TABLE,
    AskRequest,
    FeedbackRequest,
    LoginRequest,
    ProfileUpdate,
    SignupRequest,
    invalid,
    read_body,
)
from .security import PasswordChecker, make_token, read_token
from .store import PROFILE_FIELDS, EmailTaken, Store, new_id, next_utc_midnight

log = logging.getLogger("gita.server")


def default_pipeline_factory() -> AnswerPipeline:
    """`pipeline.create_pipeline()`, imported lazily so the server works without it when one is injected."""
    from pipeline import create_pipeline  # type: ignore[attr-defined, unused-ignore]

    pipe: AnswerPipeline = create_pipeline()
    return pipe


class PipelineHolder:
    """The injected pipeline, or one from `default_pipeline_factory()` created on first use (retried on later
    requests if it fails, e.g. no API key yet)."""

    def __init__(self, injected: AnswerPipeline | None) -> None:
        self._pipeline = injected
        self._lock = threading.Lock()

    def get(self) -> AnswerPipeline | None:
        if self._pipeline is not None:
            return self._pipeline
        with self._lock:
            if self._pipeline is None:
                try:
                    self._pipeline = default_pipeline_factory()
                except Exception:
                    log.exception("answer pipeline is not available")
                    return None
        return self._pipeline


class Services:
    def __init__(self, settings: Settings, pipeline: AnswerPipeline | None) -> None:
        self.settings = settings
        self.db = Database(settings.users_db_path)
        self.store = Store(self.db)
        self.passwords = PasswordChecker(settings.bcrypt_rounds)
        self.pipelines = PipelineHolder(pipeline)
        self.tasks: set[asyncio.Task[None]] = set()

    def now(self) -> datetime:
        return self.settings.clock().astimezone(timezone.utc)


def create_app(settings: Settings | None = None, pipeline: AnswerPipeline | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    setup_logging(settings.log_level)
    svc = Services(settings, pipeline)
    svc.db.init_schema()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await run_in_threadpool(svc.pipelines.get)  # create it early if possible; logged if not
        log.info("server started", extra={"fields": {"version": __version__, "users_db": settings.users_db_path}})
        yield
        if svc.tasks:  # let running answers finish storing
            await asyncio.wait(list(svc.tasks), timeout=min(settings.pipeline_timeout_s + 5, 30))

    app = FastAPI(title="Gita chatbot API", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.services = svc
    install_handlers(app)
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(RequestContextMiddleware)
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"],
                           allow_headers=["Authorization", "Content-Type", "Accept", "Accept-Language"],
                           expose_headers=["X-Request-Id", "Retry-After"])

    # ------------------------------------------------------------ helpers

    def current_user(request: Request) -> str:
        header = request.headers.get("authorization", "")
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise ApiError(401, "unauthorized")
        uid = read_token(token.strip(), settings.jwt_secret, svc.now())
        if uid is None or svc.store.user_by_id(uid) is None:
            raise ApiError(401, "unauthorized")
        return uid

    UserId = Annotated[str, Depends(current_user)]

    def user_json(uid: str) -> dict[str, Any]:
        row = svc.store.user_by_id(uid)
        if row is None:
            raise ApiError(401, "unauthorized")
        return {"id": row["id"], "email": row["email"], "created_at": row["created_at"],
                "profile": svc.store.profile(uid),
                "usage": svc.store.usage(uid, svc.now(), settings.rate_limit_per_day)}

    def auth_response(uid: str, status: int) -> JSONResponse:
        token = make_token(uid, settings.jwt_secret, svc.now(), settings.jwt_ttl_days)
        return JSONResponse({"token": token, "user": user_json(uid)}, status_code=status)

    # ------------------------------------------------------------ health, languages

    @app.get("/health")
    def health() -> JSONResponse:
        users_ok = svc.db.check()
        verses = count_verses(settings.gita_db_path)
        verses_ok = verses is not None and verses > 0
        ok = users_ok and verses_ok
        body = {"status": "ok" if ok else "error", "version": __version__,
                "checks": {"users_db": "ok" if users_ok else "error",
                           "verses_db": "ok" if verses_ok else "error", "verses": verses or 0}}
        return JSONResponse(body, status_code=200 if ok else 503)

    @app.get("/v1/languages")
    def languages() -> dict[str, Any]:
        return {"languages": LANGUAGE_TABLE}

    # ------------------------------------------------------------ auth

    @app.post("/v1/auth/signup")
    async def signup(request: Request) -> JSONResponse:
        body = await read_body(request, SignupRequest)
        pw_hash = await run_in_threadpool(svc.passwords.hash, body.password)
        try:
            uid = svc.store.create_user(body.email, pw_hash, body.language, svc.now())
        except EmailTaken:
            raise ApiError(409, "email_taken") from None
        return auth_response(uid, 201)

    @app.post("/v1/auth/login")
    async def login(request: Request) -> JSONResponse:
        body = await read_body(request, LoginRequest)
        row = svc.store.user_by_email(body.email)
        ok = await run_in_threadpool(svc.passwords.verify, body.password, row["password_hash"] if row else None)
        if not ok or row is None:
            raise ApiError(401, "invalid_credentials")
        return auth_response(row["id"], 200)

    @app.get("/v1/me")
    def me(uid: UserId) -> dict[str, Any]:
        return user_json(uid)

    @app.delete("/v1/me", status_code=204)
    def delete_me(uid: UserId) -> Response:
        svc.store.delete_user(uid)
        return Response(status_code=204)

    # ------------------------------------------------------------ profile

    @app.get("/v1/profile")
    def get_profile(uid: UserId) -> dict[str, Any]:
        return svc.store.profile(uid)

    @app.put("/v1/profile")
    async def put_profile(request: Request, uid: UserId) -> dict[str, Any]:
        body = await read_body(request, ProfileUpdate)
        changes = {k: getattr(body, k) for k in body.model_fields_set if k == "language" or k in PROFILE_FIELDS}
        return svc.store.update_profile(uid, changes, svc.now())

    @app.delete("/v1/profile")
    def delete_profile(uid: UserId) -> dict[str, Any]:
        return svc.store.clear_profile(uid, svc.now())

    # ------------------------------------------------------------ conversations

    @app.get("/v1/conversations")
    def list_conversations(uid: UserId, limit: Annotated[int, Query(ge=1, le=100)] = 50,
                           before: Annotated[str | None, Query(max_length=64)] = None) -> dict[str, Any]:
        cursor = None
        if before is not None:
            try:
                dt = datetime.fromisoformat(before.strip().replace("z", "Z"))
            except ValueError:
                raise invalid({"before": "Must be an RFC 3339 timestamp"}) from None
            cursor = ts(dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc))
        items, next_before = svc.store.list_conversations(uid, limit, cursor)
        return {"conversations": items, "next_before": next_before}

    @app.get("/v1/conversations/{conversation_id}")
    def get_conversation(conversation_id: str, uid: UserId) -> dict[str, Any]:
        conv = svc.store.get_conversation(uid, conversation_id)
        if conv is None:
            raise ApiError(404, "not_found")
        return conv

    @app.delete("/v1/conversations/{conversation_id}", status_code=204)
    def delete_conversation(conversation_id: str, uid: UserId) -> Response:
        if not svc.store.delete_conversation(uid, conversation_id):
            raise ApiError(404, "not_found")
        return Response(status_code=204)

    # ------------------------------------------------------------ ask

    @app.post("/v1/ask")
    async def ask(request: Request, uid: UserId) -> Response:
        body = await read_body(request, AskRequest)
        cid = body.conversation_id
        if cid is not None and svc.store.conversation_owner(cid) != uid:
            raise ApiError(404, "not_found")
        pipe = await run_in_threadpool(svc.pipelines.get)
        ready = getattr(pipe, "ready", None)
        if pipe is None or (callable(ready) and not ready()):
            raise ApiError(503, "service_unavailable")
        now = svc.now()
        limit = settings.rate_limit_per_day
        if not await run_in_threadpool(svc.store.count_question, uid, now, limit):
            resets = next_utc_midnight(now)
            retry_after = max(1, int((resets - now).total_seconds() + 0.999))
            raise ApiError(429, "rate_limited", details={"limit": limit, "resets_at": ts_seconds(resets)},
                           headers={"Retry-After": str(retry_after)})
        prof = svc.store.profile(uid)
        language = prof["language"]
        history = svc.store.history(cid, settings.history_turns) if cid is not None else []
        cid, user_mid = svc.store.start_turn(uid, cid, body.question, language, now)
        rid = getattr(request.state, "request_id", None)
        areq = AnswerRequest(
            question=body.question,
            profile=PipelineProfile(language=language, **{f: prof[f] for f in PROFILE_FIELDS}),
            history=[Turn(question=q, answer_placeholder=a) for q, a in history],
            request_id=rid)
        turn = AskTurn(store=svc.store, pipeline=pipe, request=areq, user_id=uid, conversation_id=cid,
                       user_message_id=user_mid, message_id=new_id("m"), language=language,
                       timeout_s=settings.pipeline_timeout_s, ping_s=settings.sse_ping_s, clock=svc.now,
                       daily_limit=limit)
        task = asyncio.create_task(turn.run())
        svc.tasks.add(task)
        task.add_done_callback(svc.tasks.discard)
        return StreamingResponse(turn.frames(), media_type="text/event-stream; charset=utf-8",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------ feedback

    @app.post("/v1/messages/{message_id}/feedback")
    async def feedback(message_id: str, request: Request, uid: UserId) -> dict[str, Any]:
        body = await read_body(request, FeedbackRequest)
        if svc.store.assistant_message_owner(message_id) != uid:
            raise ApiError(404, "not_found")
        svc.store.set_feedback(uid, message_id, body.rating, body.comment, svc.now())
        return {"message_id": message_id, "rating": body.rating, "comment": body.comment}

    return app


_app: FastAPI | None = None


def __getattr__(name: str) -> Any:
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(name)
