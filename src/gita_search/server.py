"""MCP server exposing the Gita search tools over stdio.

    python3 -m gita_search.server        (with src/ on PYTHONPATH; see scripts/mcp/gita.sh)

Environment (used by the pipeline's `cli` backend):
- GITA_LEAN_RESULTS=1: tools return lean records (see gita_search.lean) instead of full ones.
- GITA_REWRITE_CONTEXT: JSON list of recent conversation messages, passed to the query rewriter
  so follow-up questions resolve.
"""

from __future__ import annotations

import functools
import json
import os
import threading
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .core import MAX_LIMIT, GitaError, GitaSearch
from .issues import FIELDS as ISSUE_FIELDS
from .issues import report_data_issue as _report
from .lean import lean_enabled, lean_results, lean_verse, lean_verses

INSTRUCTIONS = """\
Search the Bhagavad Gita (700 verses; Sanskrit, IAST transliteration, Annie Besant's 1922 English
translation, speaker/addressee, and a one-sentence generated context per passage).
Every tool returns verse records exactly as stored; quote them, do not paraphrase them as if they
were the text. Verse ids are 'chapter.verse', e.g. '2.47'. Speakers: Krishna, Arjuna, Sanjaya,
Dhritarashtra. Use keyword_search for exact words or Sanskrit terms (diacritics optional), semantic_search
for ideas phrased differently from the 1922 English, hybrid_search when unsure, and get_verse /
get_range to read cited verses and their surroundings. If a stored field looks wrong (a typo, a
transliteration that doesn't match the Devanagari), report it with report_data_issue; don't
mention it in the answer.
"""

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)

Query = Annotated[str, Field(description="Search text in plain words.")]
Speaker = Annotated[
    str | None,
    Field(description="Only verses spoken by this speaker: Krishna, Arjuna, Sanjaya or Dhritarashtra."),
]
Chapter = Annotated[int | None, Field(description="Only verses from this chapter (1-18).")]
Limit = Annotated[int, Field(description=f"Maximum number of results (1-{MAX_LIMIT}).")]

mcp = MCPServer(name="gita", instructions=INSTRUCTIONS)
_search: GitaSearch | None = None


def search() -> GitaSearch:
    global _search
    if _search is None:
        _search = GitaSearch()
    return _search


def _rewrite_context() -> list[str] | None:
    raw = os.environ.get("GITA_REWRITE_CONTEXT")
    if not raw:
        return None
    try:
        ctx = json.loads(raw)
    except ValueError:
        return None
    return [m for m in ctx if isinstance(m, str)] if isinstance(ctx, list) else None


def _results(res: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return lean_results(res) if lean_enabled() else res


def _tool_errors(fn):
    """Turn library errors into MCP tool errors with the same clear message."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except GitaError as e:
            raise ToolError(str(e)) from e
        except RuntimeError as e:  # e.g. embedding model could not be loaded
            raise ToolError(str(e)) from e

    return wrapper


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def get_verse(id: Annotated[str, Field(description="Verse id 'chapter.verse', e.g. '2.47'.")]) -> dict[str, Any]:
    """Get one verse by id. Returns the full stored record. A malformed or non-existent id is an
    error (no nearest-match guessing)."""
    rec = search().get_verse(id)
    return lean_verse(rec) if lean_enabled() else rec


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def get_range(
    chapter: Annotated[int, Field(description="Chapter number (1-18).")],
    start: Annotated[int, Field(description="First verse number (inclusive).")],
    end: Annotated[int, Field(description="Last verse number (inclusive).")],
) -> list[dict[str, Any]]:
    """Get consecutive verses chapter.start through chapter.end, in order. A range outside the
    chapter is an error, not truncated."""
    recs = search().get_range(chapter, start, end)
    return lean_verses(recs) if lean_enabled() else recs


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def keyword_search(query: Query, speaker: Speaker = None, chapter: Chapter = None,
                   limit: Limit = 10) -> list[dict[str, Any]]:
    """Full-text search (SQLite FTS5, BM25 ranking) over translation, context and
    transliteration. Words are OR-ed; verses matching more and rarer words rank higher.
    Returns [{rank, score, verse}] where verse is the full stored record."""
    return _results(search().keyword_search(query, speaker=speaker, chapter=chapter, limit=limit))


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def semantic_search(query: Query, speaker: Speaker = None, chapter: Chapter = None,
                    limit: Limit = 10) -> list[dict[str, Any]]:
    """Meaning-based search: cosine similarity between the query and each verse's
    translation + context (local bge-small-en-v1.5 embeddings). Returns [{rank, score, verse}]."""
    return _results(search().semantic_search(query, speaker=speaker, chapter=chapter, limit=limit))


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def hybrid_search(query: Query, speaker: Speaker = None, chapter: Chapter = None,
                  limit: Limit = 10) -> list[dict[str, Any]]:
    """Keyword and semantic search combined by reciprocal rank fusion (k=60). Returns
    [{rank, score, keyword_rank, semantic_rank, verse}]; a null rank means that method did not
    retrieve the verse."""
    return _results(search().hybrid_search(query, speaker=speaker, chapter=chapter, limit=limit,
                                           context=_rewrite_context()))


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, idempotentHint=False, openWorldHint=False))
@_tool_errors
def report_data_issue(
    verse_id: Annotated[str, Field(description="Verse id 'chapter.verse', e.g. '18.66'.")],
    field: Annotated[str, Field(description="Which stored field looks wrong: " + ", ".join(ISSUE_FIELDS) + ".")],
    description: Annotated[str, Field(description="What looks wrong, in one or two sentences.")],
) -> dict[str, Any]:
    """Report a suspected problem in the stored verse data (a typo, a transliteration that doesn't
    match the Devanagari, a wrong speaker...) for a maintainer to check against the sources. Use
    this instead of mentioning the problem in your answer. Returns the logged report."""
    entry = _report(search(), verse_id, field, description)
    return {"logged": True, "verse_id": entry["verse_id"], "field": entry["field"]}


def _warm_up() -> None:
    """Load the index and embedding model in the background so the first query is fast."""
    try:
        from . import embeddings

        search()._ensure_vectors()
        embeddings.embed_query("warm up")
    except Exception:
        pass  # errors surface, with a clear message, on the first tool call instead


def main() -> None:
    threading.Thread(target=_warm_up, daemon=True).start()
    mcp.run("stdio")


if __name__ == "__main__":
    main()
