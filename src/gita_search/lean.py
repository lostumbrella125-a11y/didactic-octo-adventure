"""Lean tool results for the answering agent.

The agent never writes verse text (it cites with placeholders and the renderer inserts the stored
text), so it does not need the Sanskrit, the transliteration or the source notes in every tool
result. Lean results keep what it needs to choose and explain verses: id, speaker, chapter, the
English translation (needed to copy exact {{quote:ID|...}} text) and the context sentence, plus
the rank for search results. get_verse / get_range also keep the addressee, so the agent knows who
is speaking to whom.

Used in-process by the pipeline's API backend and by the MCP server when GITA_LEAN_RESULTS=1.
"""

from __future__ import annotations

import os
from typing import Any

LEAN_ENV = "GITA_LEAN_RESULTS"
SEARCH_FIELDS = ("id", "speaker", "chapter", "translation", "context")
READ_FIELDS = ("id", "speaker", "addressee", "chapter", "translation", "context")


def lean_enabled() -> bool:
    return os.environ.get(LEAN_ENV, "").strip().lower() in ("1", "true", "yes", "on")


def lean_verse(rec: dict[str, Any], fields: tuple[str, ...] = READ_FIELDS) -> dict[str, Any]:
    out = {k: rec[k] for k in fields if k in rec}
    if rec.get("speaker_secondary"):
        out["speaker_secondary"] = rec["speaker_secondary"]
    return out


def lean_verses(recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [lean_verse(r) for r in recs]


def lean_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """[{rank, score, ..., verse: record}] -> [{rank, id, speaker, chapter, translation, context}]."""
    out = []
    for r in results:
        item: dict[str, Any] = {"rank": r.get("rank")}
        item.update(lean_verse(r["verse"], SEARCH_FIELDS))
        out.append(item)
    return out
