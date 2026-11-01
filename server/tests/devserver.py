"""Dev/test server: the real app with the FakePipeline injected (no model, no API key). Not for production.

    JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))') \
    PYTHONPATH=src:server:server/tests uvicorn devserver:app --port 8000

Uses the normal env vars (section 8). Extra, for demos/tests only: FAKE_PIPELINE_DELAY_S (seconds the fake
pipeline waits before answering; shows `: ping` keep-alives when larger than the ping interval) and
SSE_PING_S (ping interval, default 15).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (HERE.parents[1] / "src", HERE.parent, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from fake_pipeline import FakePipeline
from gita_server.app import create_app
from gita_server.config import Settings

settings = Settings.from_env()
settings.sse_ping_s = float(os.environ.get("SSE_PING_S", "15"))
pipeline = FakePipeline()
delay = float(os.environ.get("FAKE_PIPELINE_DELAY_S", "0"))
if delay > 0:
    pipeline.mode, pipeline.delay = "slow", delay
app = create_app(settings, pipeline)
