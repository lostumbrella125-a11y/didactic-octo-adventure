"""Build the search index inside data/gita.sqlite.

    python3 -m gita_search.index [--db PATH] [--skip-embeddings]

Adds three tables next to `verses` and never modifies `verses` itself:
  verses_fts        FTS5 index (external content = verses) over translation, context, transliteration
  verse_embeddings  one float32 vector per verse id (embedding of translation + context)
  index_meta        model name, vector size and fingerprints used to detect a stale index
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import time

from .core import (
    DEFAULT_DB_PATH,
    EMB_TABLE,
    FTS_COLUMNS,
    FTS_TABLE,
    META_TABLE,
    embedding_rows,
    embedding_text,
    fingerprint,
    fts_rows,
)


def build_fts(con: sqlite3.Connection) -> None:
    con.execute(f"DROP TABLE IF EXISTS {FTS_TABLE}")
    # remove_diacritics 2 lets "karmani" match "karmaṇi" in the IAST transliteration.
    con.execute(
        f"CREATE VIRTUAL TABLE {FTS_TABLE} USING fts5({', '.join(FTS_COLUMNS)}, "
        "content='verses', content_rowid='rowid', tokenize='unicode61 remove_diacritics 2')"
    )
    con.execute(f"INSERT INTO {FTS_TABLE}({FTS_TABLE}) VALUES('rebuild')")
    _set_meta(con, fts_fingerprint=fingerprint(fts_rows(con)), fts_columns=",".join(FTS_COLUMNS))


def build_embeddings(con: sqlite3.Connection) -> None:
    from . import embeddings

    rows = embedding_rows(con)
    texts = [embedding_text(translation, context) for _, translation, context in rows]
    vecs = embeddings.embed_passages(texts)
    con.execute(f"DROP TABLE IF EXISTS {EMB_TABLE}")
    con.execute(
        f"CREATE TABLE {EMB_TABLE} (id TEXT PRIMARY KEY REFERENCES verses(id), vector BLOB NOT NULL)"
    )
    con.executemany(
        f"INSERT INTO {EMB_TABLE} (id, vector) VALUES (?, ?)",
        [(vid, vec.astype("float32").tobytes()) for (vid, _, _), vec in zip(rows, vecs, strict=True)],
    )
    _set_meta(
        con,
        embedding_model=embeddings.MODEL_NAME,
        embedding_dim=str(vecs.shape[1]),
        embedding_text="translation + '\\n' + context",
        embedding_fingerprint=fingerprint(rows),
    )


def _set_meta(con: sqlite3.Connection, **values: str) -> None:
    con.execute(f"CREATE TABLE IF NOT EXISTS {META_TABLE} (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.executemany(
        f"INSERT OR REPLACE INTO {META_TABLE} (key, value) VALUES (?, ?)", list(values.items())
    )


def build(db_path: str = DEFAULT_DB_PATH, embeddings: bool = True) -> None:
    con = sqlite3.connect(db_path)
    try:
        with con:
            t = time.time()
            build_fts(con)
            print(f"keyword index: {FTS_TABLE} built in {time.time() - t:.1f}s", file=sys.stderr)
            if embeddings:
                t = time.time()
                build_embeddings(con)
                n = con.execute(f"SELECT COUNT(*) FROM {EMB_TABLE}").fetchone()[0]
                print(f"embeddings: {n} vectors built in {time.time() - t:.1f}s", file=sys.stderr)
        con.execute("VACUUM")
    finally:
        con.close()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--db", default=DEFAULT_DB_PATH, help="SQLite file (default: data/gita.sqlite)")
    p.add_argument("--skip-embeddings", action="store_true", help="only build the keyword index")
    args = p.parse_args(argv)
    build(args.db, embeddings=not args.skip_embeddings)


if __name__ == "__main__":
    main()
