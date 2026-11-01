"""Pipeline configuration from the environment (CONTRACT section 8)."""

from __future__ import annotations

import os
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = REPO_ROOT / "data" / "gita.sqlite"


def _flag(value: str | None) -> bool | None:
    if value is None or not value.strip():
        return None
    return value.strip().lower() in ("1", "true", "yes", "on")


def _resolve_db(path: str | None) -> str:
    if not path:
        return str(DEFAULT_DB)
    p = Path(path).expanduser()
    if not p.is_absolute() and not p.exists() and (REPO_ROOT / p).exists():
        p = REPO_ROOT / p
    return str(p)


@dataclass
class PipelineConfig:
    backend: str = "api"  # api | cli | fake
    model: str = "claude-opus-5-5"  # the agent loop (and its validator retries)
    rewrite_model: str | None = None  # query rewriting in hybrid_search; None: same as `model`
    direct_model: str | None = None  # the direct-lookup shortcut (and its retry); None: same as `model`
    db_path: str = str(DEFAULT_DB)
    timeout_s: float = 120.0
    history_turns: int = 10
    retries: int = 1  # validator retries before redaction
    effort: str = "medium"  # agent effort (output_config.effort)
    direct_effort: str = "low"  # effort for the direct-lookup call
    max_tokens: int = 16000
    rewrite: bool | None = None  # query rewriting in hybrid_search (None: GITA_REWRITE, default on)
    claude_bin: str = "claude"

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> PipelineConfig:
        e = os.environ if env is None else env
        return cls(
            backend=(e.get("GITA_AGENT_BACKEND") or "api").strip().lower(),
            model=(e.get("GITA_AGENT_MODEL") or "claude-opus-5-5").strip(),
            rewrite_model=(e.get("GITA_REWRITE_MODEL") or "").strip() or None,
            direct_model=(e.get("GITA_DIRECT_MODEL") or "").strip() or None,
            db_path=_resolve_db(e.get("GITA_DB_PATH") or e.get("GITA_DB")),
            timeout_s=float(e.get("PIPELINE_TIMEOUT_S") or 120),
            history_turns=int(e.get("HISTORY_TURNS") or 10),
            retries=int(e.get("PIPELINE_RETRIES") or 1),
            effort=(e.get("GITA_AGENT_EFFORT") or "medium").strip(),
            direct_effort=(e.get("GITA_DIRECT_EFFORT") or "low").strip(),
            max_tokens=int(e.get("GITA_AGENT_MAX_TOKENS") or 16000),
            rewrite=_flag(e.get("GITA_REWRITE")),
            claude_bin=(e.get("GITA_CLAUDE_BIN") or "claude").strip(),
        )

    @classmethod
    def coerce(cls, config: PipelineConfig | dict[str, Any] | None) -> PipelineConfig:
        if config is None:
            return cls.from_env()
        if isinstance(config, cls):
            return config
        base = cls.from_env()
        names = {f.name for f in fields(cls)}
        for k, v in dict(config).items():  # type: ignore[arg-type]
            if k in names:
                setattr(base, k, v)
        base.db_path = _resolve_db(base.db_path)
        return base
