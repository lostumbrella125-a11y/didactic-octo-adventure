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
                  limit: int = 10) -> list[dict]:
    """Keyword + semantic results combined with reciprocal rank fusion."""
    return _search().hybrid_search(query, speaker=speaker, chapter=chapter, limit=limit)


__all__ = [
    "DEFAULT_DB_PATH", "GitaError", "GitaSearch", "IndexMissingError", "InvalidArgumentError",
    "VerseNotFoundError", "get_verse", "get_range", "keyword_search", "semantic_search",
    "hybrid_search",
]
