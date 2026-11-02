"""Answer pipeline (CONTRACT sections 2, 5, 6, 7, 9).

    from pipeline import create_pipeline
    pipe = create_pipeline()                 # reads the environment (CONTRACT section 8)
    for ev in pipe.stream(AnswerRequest(...)):
        ...                                  # Status* (TextDelta | VerseCardEvent)* (Done | PipelineError)

Backends: GITA_AGENT_BACKEND=api (default; Anthropic SDK, tools in-process) or cli (Claude Code
CLI + MCP server; local dev/eval). `fake` returns pipeline.fake.FakePipeline.
"""

from __future__ import annotations

from typing import Any

from .config import PipelineConfig
from .interface import AnswerPipeline


def create_pipeline(config: PipelineConfig | dict[str, Any] | None = None) -> AnswerPipeline:
    """Build the pipeline from `config` (a PipelineConfig, a dict of its fields overriding the
    environment, or None for the environment alone). Never contacts the model provider: a missing
    API key shows up as a `service_unavailable` PipelineError on the first request."""
    cfg = PipelineConfig.coerce(config)
    from render import VerseStore

    store = VerseStore(cfg.db_path)
    if cfg.backend == "fake":
        from .fake import FakePipeline
        return FakePipeline(store)
    from .core import GitaPipeline, make_backend
    return GitaPipeline(cfg, make_backend(cfg, store), store)


__all__ = ["PipelineConfig", "create_pipeline"]
