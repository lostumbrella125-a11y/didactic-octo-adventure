"""MCP server exposing the Gita search tools over stdio.

    python3 -m gita_search.server        (with src/ on PYTHONPATH; see scripts/mcp/gita.sh)
"""

from __future__ import annotations

import functools
import threading
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .core import MAX_LIMIT, GitaError, GitaSearch

INSTRUCTIONS = """\
Search the Bhagavad Gita (700 verses; Sanskrit, IAST transliteration, Annie Besant's 1922 English
translation, speaker/addressee, and a one-sentence generated context per passage).
Every tool returns verse records exactly as stored; quote them, do not paraphrase them as if they
were the text. Verse ids are 'chapter.verse', e.g. '2.47'. Speakers: Krishna, Arjuna, Sanjaya,
Dhritarashtra. Use keyword_search for exact words or Sanskrit terms (diacritics optional), semantic_search
for ideas phrased differently from the 1922 English, hybrid_search when unsure, and get_verse /
get_range to read cited verses and their surroundings.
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
    return search().get_verse(id)


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def get_range(
    chapter: Annotated[int, Field(description="Chapter number (1-18).")],
    start: Annotated[int, Field(description="First verse number (inclusive).")],
    end: Annotated[int, Field(description="Last verse number (inclusive).")],
) -> list[dict[str, Any]]:
    """Get consecutive verses chapter.start through chapter.end, in order. A range outside the
    chapter is an error, not truncated."""
    return search().get_range(chapter, start, end)


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def keyword_search(query: Query, speaker: Speaker = None, chapter: Chapter = None,
                   limit: Limit = 10) -> list[dict[str, Any]]:
    """Full-text search (SQLite FTS5, BM25 ranking) over translation, context and
    transliteration. Words are OR-ed; verses matching more and rarer words rank higher.
    Returns [{rank, score, verse}] where verse is the full stored record."""
    return search().keyword_search(query, speaker=speaker, chapter=chapter, limit=limit)


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def semantic_search(query: Query, speaker: Speaker = None, chapter: Chapter = None,
                    limit: Limit = 10) -> list[dict[str, Any]]:
    """Meaning-based search: cosine similarity between the query and each verse's
    translation + context (local bge-small-en-v1.5 embeddings). Returns [{rank, score, verse}]."""
    return search().semantic_search(query, speaker=speaker, chapter=chapter, limit=limit)


@mcp.tool(annotations=READ_ONLY)
@_tool_errors
def hybrid_search(query: Query, speaker: Speaker = None, chapter: Chapter = None,
                  limit: Limit = 10) -> list[dict[str, Any]]:
    """Keyword and semantic search combined by reciprocal rank fusion (k=60). Returns
    [{rank, score, keyword_rank, semantic_rank, verse}]; a null rank means that method did not
    retrieve the verse."""
    return search().hybrid_search(query, speaker=speaker, chapter=chapter, limit=limit)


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
