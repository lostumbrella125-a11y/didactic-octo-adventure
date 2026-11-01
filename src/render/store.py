"""Read-only access to the stored verse records in data/gita.sqlite.

This is the only place the renderer and the validator get verse text from. Nothing here edits,
normalises or "fixes" the stored text.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "gita.sqlite"

_ID_RE = re.compile(r"\s*(\d{1,3})\.(\d{1,3})\s*")


@dataclass(frozen=True)
class Verse:
    id: str
    chapter: int
    verse: int
    sanskrit: str
    transliteration: str
    translation: str
    translator: str
    speaker: str
    addressee: str


def parse_id(text: str) -> tuple[int, int] | None:
    """'2.47' -> (2, 47). Anything else -> None. Never guesses."""
    m = _ID_RE.fullmatch(text)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


class VerseStore:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(f"verse database not found: {self.db_path}")
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        try:
            rows = conn.execute(
                "SELECT id, chapter, verse, sanskrit, transliteration, translation, translator, "
                "speaker, addressee FROM verses ORDER BY chapter, verse"
            ).fetchall()
        finally:
            conn.close()
        self._by_key: dict[tuple[int, int], Verse] = {}
        for r in rows:
            v = Verse(*r)
            self._by_key[(v.chapter, v.verse)] = v

    def get(self, chapter: int, verse: int) -> Verse | None:
        return self._by_key.get((chapter, verse))

    def get_id(self, text: str) -> Verse | None:
        key = parse_id(text)
        return self._by_key.get(key) if key else None

    def range(self, start: str, end: str) -> list[Verse] | None:
        """Verses start..end inclusive, same chapter only. None if any part is invalid."""
        a, b = parse_id(start), parse_id(end)
        if not a or not b or a[0] != b[0] or a[1] > b[1]:
            return None
        verses = [self._by_key.get((a[0], n)) for n in range(a[1], b[1] + 1)]
        if any(v is None for v in verses):
            return None
        return verses  # type: ignore[return-value]

    def all(self) -> list[Verse]:
        return list(self._by_key.values())


_default: VerseStore | None = None


def default_store() -> VerseStore:
    global _default
    if _default is None:
        _default = VerseStore()
    return _default
