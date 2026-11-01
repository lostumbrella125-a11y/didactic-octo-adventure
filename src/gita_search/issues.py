"""Data-issue reports from the agent: one JSON line per report in data/issues.jsonl.

The agent never mentions typos or other problems in the stored text to the user. When it notices
one, it calls the `report_data_issue` tool instead, and the report lands here for a maintainer to
check against the sources (see data/FIXES.md for how fixes are made).

The path can be changed with the GITA_ISSUES_PATH environment variable (the eval runs use this to
keep their reports with the run's results).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .core import DEFAULT_DB_PATH, GitaSearch, InvalidArgumentError

DEFAULT_ISSUES_PATH = Path(DEFAULT_DB_PATH).with_name("issues.jsonl")
FIELDS = ("sanskrit", "transliteration", "translation", "speaker", "addressee", "context", "other")
MAX_DESCRIPTION = 2000


def issues_path() -> Path:
    return Path(os.environ.get("GITA_ISSUES_PATH") or DEFAULT_ISSUES_PATH)


def report_data_issue(search: GitaSearch, verse_id: str, field: str, description: str,
                      path: str | Path | None = None) -> dict:
    """Validate and append one report. Returns the stored record."""
    rec = search.get_verse(verse_id)  # raises for a malformed or unknown id
    field = (field or "").strip().lower()
    if field not in FIELDS:
        raise InvalidArgumentError(f"field must be one of {', '.join(FIELDS)}, got {field!r}")
    description = (description or "").strip()
    if not description:
        raise InvalidArgumentError("description must not be empty")
    entry = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "verse_id": rec["id"],
        "field": field,
        "description": description[:MAX_DESCRIPTION],
        "stored_value": rec.get(field) if field != "other" else None,
        "status": "open",
    }
    out = Path(path) if path else issues_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    # one write() on an O_APPEND file: concurrent agents don't interleave lines
    fd = os.open(out, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)
    return entry
