"""Search tools over data/gita.sqlite.

Every function returns verse records exactly as stored in the database (the same shape as
data/gita.json). Nothing here generates or rewrites verse text.
"""

from .core import (
    DEFAULT_DB_PATH,
    GitaError,
    GitaSearch,
    IndexMissingError,
    InvalidArgumentError,
    VerseNotFoundError,
)
from .query import VerseRef, parse_query
from .rewrite import ClaudeRewriter, RewriteError

_default: GitaSearch | None = None


def _search() -> GitaSearch:
    global _default
    if _default is None:
        _default = GitaSearch()
    return _default


def get_verse(id: str) -> dict:
    """One verse by id, e.g. "2.47"."""
    return _search().get_verse(id)


def get_range(chapter: int, start: int, end: int) -> list[dict]:
    """Verses chapter.start through chapter.end, inclusive."""
    return _search().get_range(chapter, start, end)


def keyword_search(query: str, speaker: str | None = None, chapter: int | None = None,
                   limit: int = 10) -> list[dict]:
    """Full-text search (SQLite FTS5, BM25)."""
    return _search().keyword_search(query, speaker=speaker, chapter=chapter, limit=limit)


def semantic_search(query: str, speaker: str | None = None, chapter: int | None = None,
                    limit: int = 10) -> list[dict]:
    """Embedding search over translation + context."""
    return _search().semantic_search(query, speaker=speaker, chapter=chapter, limit=limit)


def hybrid_search(query: str, speaker: str | None = None, chapter: int | None = None,
                  limit: int = 10, *, rewrite: bool | None = None, rewriter=None,
                  route: bool = True, detect_filters: bool = True) -> list[dict]:
    """Keyword + semantic results combined with reciprocal rank fusion. Verse references are
    answered by get_verse / get_range, a named speaker or chapter becomes a filter, and with
    rewrite=True an LLM rewrites the query into Gita vocabulary first (see GitaSearch)."""
    return _search().hybrid_search(query, speaker=speaker, chapter=chapter, limit=limit,
                                   rewrite=rewrite, rewriter=rewriter, route=route,
                                   detect_filters=detect_filters)


def plan(query: str, speaker: str | None = None, chapter: int | None = None, **kwargs) -> dict:
    """How hybrid_search would handle a query (route, references, filters, queries)."""
    return _search().plan(query, speaker=speaker, chapter=chapter, **kwargs)


__all__ = [
    "DEFAULT_DB_PATH", "GitaError", "GitaSearch", "IndexMissingError", "InvalidArgumentError",
    "VerseNotFoundError", "get_verse", "get_range", "keyword_search", "semantic_search",
    "hybrid_search", "plan", "parse_query", "VerseRef", "ClaudeRewriter", "RewriteError",
]
