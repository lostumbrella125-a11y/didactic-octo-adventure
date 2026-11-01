"""The agent's tools for the API backend: definitions (Anthropic tool format) and an in-process
executor over gita_search that returns lean results.

The definitions are a constant (fixed order, fixed text) so that they form a stable, cacheable
prefix of every request. The last one carries a cache_control breakpoint.
"""

from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, field
from typing import Any, Callable

from gita_search import GitaError, GitaSearch
from gita_search.core import MAX_LIMIT
from gita_search.issues import FIELDS as ISSUE_FIELDS
from gita_search.issues import report_data_issue
from gita_search.lean import lean_results, lean_verse, lean_verses

SEARCH_TOOLS = ("keyword_search", "semantic_search", "hybrid_search")
_FILTERS = {
    "speaker": {"type": "string", "enum": ["Krishna", "Arjuna", "Sanjaya", "Dhritarashtra"],
                "description": "Only verses spoken by this speaker."},
    "chapter": {"type": "integer", "minimum": 1, "maximum": 18, "description": "Only verses from this chapter."},
    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT,
              "description": "Maximum number of results (default 10)."},
}
_QUERY = {"type": "string", "description": "Search text in plain English words (always English, "
                                           "whatever language the user writes in)."}


def _search_tool(name: str, description: str) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": {"query": _QUERY, **_FILTERS},
            "required": ["query"],
            "additionalProperties": False,
        },
    }


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "get_verse",
        "description": "Get one verse by id ('chapter.verse', e.g. '2.47'). Returns id, speaker, "
                       "addressee, chapter, English translation and context. A malformed or "
                       "non-existent id is an error (no guessing).",
        "input_schema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "Verse id, e.g. '2.47'."}},
            "required": ["id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_range",
        "description": "Get consecutive verses chapter.start through chapter.end, in order (e.g. to "
                       "read the neighbours of a verse). A range outside the chapter is an error.",
        "input_schema": {
            "type": "object",
            "properties": {
                "chapter": {"type": "integer", "minimum": 1, "maximum": 18},
                "start": {"type": "integer", "minimum": 1, "description": "First verse (inclusive)."},
                "end": {"type": "integer", "minimum": 1, "description": "Last verse (inclusive)."},
            },
            "required": ["chapter", "start", "end"],
            "additionalProperties": False,
        },
    },
    _search_tool("keyword_search", "Full-text search (BM25) over the English translation, context and "
                                   "transliteration. Use for exact words or Sanskrit terms. Returns "
                                   "[{rank, id, speaker, chapter, translation, context}]."),
    _search_tool("semantic_search", "Meaning-based search over translation + context, for ideas phrased "
                                    "differently from the 1922 English. Returns [{rank, id, speaker, "
                                    "chapter, translation, context}]."),
    _search_tool("hybrid_search", "Keyword + semantic search combined; verse references are looked up "
                                  "directly and a named speaker or chapter becomes a filter. Use when "
                                  "unsure. Returns [{rank, id, speaker, chapter, translation, context}]."),
    {
        "name": "report_data_issue",
        "description": "Report a suspected problem in the stored verse data (a typo, a wrong speaker...) "
                       "for a maintainer. Use this instead of mentioning the problem in your answer.",
        "input_schema": {
            "type": "object",
            "properties": {
                "verse_id": {"type": "string", "description": "Verse id, e.g. '18.66'."},
                "field": {"type": "string", "enum": list(ISSUE_FIELDS)},
                "description": {"type": "string", "description": "What looks wrong, in one or two sentences."},
            },
            "required": ["verse_id", "field", "description"],
            "additionalProperties": False,
        },
    },
]


def cached_tools() -> list[dict[str, Any]]:
    """The tool list with a cache_control breakpoint on the last tool (a fresh copy)."""
    tools = [dict(t) for t in TOOL_DEFINITIONS]
    tools[-1] = {**tools[-1], "cache_control": {"type": "ephemeral"}}
    return tools


@dataclass
class ToolOutcome:
    content: str  # JSON text for the tool_result block
    is_error: bool = False
    stage: str | None = None  # status stage for the UI: searching | reading
    detail: str | None = None
    verse_ids: list[str] = field(default_factory=list)


class ToolExecutor:
    """Runs one request's tool calls in-process. `rewrite_context` (recent conversation messages)
    and `rewriter` go to hybrid_search's query rewriting; `on_usage` receives rewrite usage."""

    def __init__(self, search: GitaSearch, rewriter: Callable | None = None,
                 rewrite_context: list[str] | None = None, on_usage: Callable[[dict], None] | None = None):
        self.search = search
        self.rewriter = rewriter
        self.rewrite_context = rewrite_context or None
        self.on_usage = on_usage

    def _rewriter(self):
        if self.rewriter is None:
            return None
        base, ctx, on_usage = self.rewriter, self.rewrite_context, self.on_usage
        try:
            params = inspect.signature(base).parameters
        except (TypeError, ValueError):
            params = {}  # type: ignore[assignment]
        rich = "on_usage" in params and "context" in params

        def rw(query: str, context: list[str] | None = None) -> list[str]:
            if rich:
                return base(query, context=context or ctx, on_usage=on_usage)
            return base(query)  # a plain str -> list[str] rewriter
        return rw

    def run(self, name: str, args: dict[str, Any]) -> ToolOutcome:
        try:
            return self._run(name, args if isinstance(args, dict) else {})
        except GitaError as e:
            return ToolOutcome(json.dumps({"error": str(e)}, ensure_ascii=False), is_error=True)
        except (TypeError, ValueError, KeyError) as e:
            return ToolOutcome(json.dumps({"error": f"invalid arguments for {name}: {e}"}), is_error=True)
        except RuntimeError as e:  # e.g. the embedding model could not be loaded
            return ToolOutcome(json.dumps({"error": f"{name} is unavailable: {e}"}), is_error=True)

    def _run(self, name: str, a: dict[str, Any]) -> ToolOutcome:
        s = self.search
        if name == "get_verse":
            rec = s.get_verse(str(a["id"]))
            return ToolOutcome(_dump(lean_verse(rec)), stage="reading", detail=rec["id"], verse_ids=[rec["id"]])
        if name == "get_range":
            ch, start, end = int(a["chapter"]), int(a["start"]), int(a["end"])
            recs = s.get_range(ch, start, end)
            detail = f"{ch}.{start}" if start == end else f"{ch}.{start}-{ch}.{end}"
            return ToolOutcome(_dump(lean_verses(recs)), stage="reading", detail=detail,
                               verse_ids=[r["id"] for r in recs])
        if name in SEARCH_TOOLS:
            query = str(a.get("query", ""))
            speaker, chapter, limit = a.get("speaker"), a.get("chapter"), int(a.get("limit") or 10)
            if name == "keyword_search":
                res = s.keyword_search(query, speaker=speaker, chapter=chapter, limit=limit)
            elif name == "semantic_search":
                res = s.semantic_search(query, speaker=speaker, chapter=chapter, limit=limit)
            else:
                res = s.hybrid_search(query, speaker=speaker, chapter=chapter, limit=limit,
                                      rewriter=self._rewriter(), context=self.rewrite_context)
            return ToolOutcome(_dump(lean_results(res)), stage="searching",
                               verse_ids=[r["verse"]["id"] for r in res])
        if name == "report_data_issue":
            entry = report_data_issue(s, str(a["verse_id"]), str(a["field"]), str(a["description"]))
            return ToolOutcome(_dump({"logged": True, "verse_id": entry["verse_id"], "field": entry["field"]}))
        return ToolOutcome(json.dumps({"error": f"unknown tool {name!r}"}), is_error=True)


def status_for(name: str, args: Any) -> tuple[str | None, str | None]:
    """The UI status for a tool call, known before it runs: (stage, detail)."""
    a = args if isinstance(args, dict) else {}
    if name in SEARCH_TOOLS:
        return "searching", None
    if name == "get_verse":
        return "reading", str(a.get("id", "")) or None
    if name == "get_range":
        ch, start, end = a.get("chapter"), a.get("start"), a.get("end")
        return "reading", f"{ch}.{start}" if start == end else f"{ch}.{start}-{ch}.{end}"
    return None, None


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
