"""Settings from the environment (CONTRACT section 8)."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone


class ConfigError(RuntimeError):
    """Raised when the configuration is unusable; the server refuses to start."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _int(env: Mapping[str, str], name: str, default: int, minimum: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}")
    return value


def _float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc
    if value <= 0:
        raise ConfigError(f"{name} must be > 0")
    return value


@dataclass
class Settings:
    jwt_secret: str
    jwt_ttl_days: int = 30
    users_db_path: str = "var/users.sqlite"
    gita_db_path: str = "data/gita.sqlite"
    rate_limit_per_day: int = 30
    pipeline_timeout_s: float = 120.0
    history_turns: int = 10
    log_level: str = "INFO"
    cors_origins: list[str] = field(default_factory=list)
    # Not configurable from the environment (code/tests only).
    bcrypt_rounds: int = 12
    sse_ping_s: float = 15.0
    max_body_bytes: int = 64 * 1024
    clock: Callable[[], datetime] = utc_now

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if not self.jwt_secret or len(self.jwt_secret) < 32:
            raise ConfigError("JWT_SECRET is required and must be at least 32 characters")
        if self.rate_limit_per_day < 1:
            raise ConfigError("RATE_LIMIT_PER_DAY must be >= 1")
        if self.history_turns < 0:
            raise ConfigError("HISTORY_TURNS must be >= 0")
        if self.pipeline_timeout_s <= 0:
            raise ConfigError("PIPELINE_TIMEOUT_S must be > 0")
        if not 4 <= self.bcrypt_rounds <= 31:
            raise ConfigError("bcrypt_rounds must be between 4 and 31")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        e: Mapping[str, str] = os.environ if env is None else env
        origins = [o.strip() for o in e.get("CORS_ORIGINS", "").split(",") if o.strip()]
        return cls(
            jwt_secret=e.get("JWT_SECRET", ""),
            jwt_ttl_days=_int(e, "JWT_TTL_DAYS", 30, 1),
            users_db_path=e.get("USERS_DB_PATH", "").strip() or "var/users.sqlite",
            gita_db_path=e.get("GITA_DB_PATH", "").strip() or "data/gita.sqlite",
            rate_limit_per_day=_int(e, "RATE_LIMIT_PER_DAY", 30, 1),
            pipeline_timeout_s=_float(e, "PIPELINE_TIMEOUT_S", 120.0),
            history_turns=_int(e, "HISTORY_TURNS", 10, 0),
            log_level=(e.get("LOG_LEVEL", "").strip() or "INFO").upper(),
            cors_origins=origins,
        )
