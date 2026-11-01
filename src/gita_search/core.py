"""Read-only query layer over data/gita.sqlite.

Records are rebuilt from the `verses` table into the data/gita.json shape and returned as stored.
Search results wrap the record: {"rank", "score", "verse": <record>} so that ranking information
never mixes with verse fields.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import sqlite3
import threading

import numpy as np

from .query import parse_query

log = logging.getLogger("gita.search")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DB_PATH = os.environ.get("GITA_DB", os.path.join(ROOT, "data", "gita.sqlite"))

MAX_LIMIT = 50
RRF_K = 60  # standard reciprocal-rank-fusion constant
# With query rewriting, each query adds only its top-N verses to the cross-query fusion. Deeper
# lists let verses that are mediocre for every query outrank the best match of each one.
REWRITE_FUSION_DEPTH = 10
FTS_TABLE = "verses_fts"
EMB_TABLE = "verse_embeddings"
META_TABLE = "index_meta"

# FTS columns and their BM25 weights (translation counts most).
FTS_COLUMNS = ("translation", "context", "transliteration")
FTS_WEIGHTS = (2.0, 1.0, 1.0)

_ID_RE = re.compile(r"^(\d{1,2})\.(\d{1,3})$")
_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
# Dropped from keyword queries (unless the query is only stopwords) so filler words in a
# natural-language question don't outweigh the content words under OR matching.
STOPWORDS = frozenset(
    "a an and are as at be been but by can cannot could did do does for from had has have he her "
    "him his how i if in into is it its me my no not of on or our she so that the their them then "
    "there these they this those to was we were what when where which who whom why will with would "
    "you your".split()
)

_VERSE_COLS = (
    "id, chapter, verse, sanskrit, transliteration, translation, translator, speaker, addressee, "
    "context, context_generated, speaker_basis, source_sanskrit, source_transliteration, "
    "source_translation, speaker_secondary"
)


class GitaError(Exception):
    """Base class for errors returned to callers."""


class InvalidArgumentError(GitaError, ValueError):
    """A malformed argument (bad id format, unknown speaker, limit out of range, ...)."""


class VerseNotFoundError(GitaError, LookupError):
    """A well-formed reference to a verse that does not exist."""


class IndexMissingError(GitaError, RuntimeError):
    """The search index is absent or out of date; run `python3 -m gita_search.index`."""


def embedding_text(translation: str, context: str) -> str:
    """The text embedded for each verse: translation followed by its context sentence."""
    return f"{translation}\n{context}"


def fingerprint(rows) -> str:
    """Hash of the indexed text, so a changed `verses` table is detected as a stale index."""
    h = hashlib.sha256()
    for row in rows:
        for field in row:
            h.update(str(field).encode("utf-8"))
            h.update(b"\x1f")
        h.update(b"\x1e")
    return h.hexdigest()


def fts_rows(con: sqlite3.Connection):
    return con.execute(f"SELECT id, {', '.join(FTS_COLUMNS)} FROM verses ORDER BY rowid").fetchall()


def embedding_rows(con: sqlite3.Connection):
    return con.execute("SELECT id, translation, context FROM verses ORDER BY rowid").fetchall()


def row_to_record(row: tuple) -> dict:
    (vid, chapter, verse, sanskrit, translit, translation, translator, speaker, addressee,
     context, context_generated, speaker_basis, src_sa, src_tr, src_en, speaker2) = row
    rec = {
        "id": vid,
        "chapter": chapter,
        "verse": verse,
        "sanskrit": sanskrit,
        "transliteration": translit,
        "translation": translation,
        "translator": translator,
        "speaker": speaker,
        "addressee": addressee,
        "context": context,
        "context_generated": bool(context_generated),
        "speaker_basis": speaker_basis,
        "sources": {"sanskrit": src_sa, "transliteration": src_tr, "translation": src_en},
    }
    if speaker2:  # 1.21 and 1.28: the speaker changes mid-verse
        rec["speaker_secondary"] = speaker2
    return rec


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.environ.get(name, "").strip().lower()
    if not value:
        return default
    return value in ("1", "true", "yes", "on")


class GitaSearch:
    def __init__(self, db_path: str = DEFAULT_DB_PATH, *, rewrite: bool | None = None,
                 rewriter=None):
        """`rewrite` sets whether hybrid_search rewrites queries by default (None: read the
        GITA_REWRITE environment variable; ON unless it is 0/false/no/off). `rewriter` is any
        callable str -> list[str]; the default asks Claude (see gita_search.rewrite).

        When rewriting is on only by default (the caller didn't pass rewrite=True) and the rewriter
        fails, the search runs on the original query alone and logs a warning; with an explicit
        rewrite=True the error is raised."""
        self.rewrite_default = _env_flag("GITA_REWRITE", default=True) if rewrite is None else bool(rewrite)
        self.rewriter = rewriter
        if not os.path.exists(db_path):
            raise GitaError(f"database not found: {db_path}")
        self.db_path = db_path
        self._con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, check_same_thread=False)
        self._lock = threading.Lock()
        rows = self._query("SELECT chapter, COUNT(*) FROM verses GROUP BY chapter ORDER BY chapter")
        self.chapter_sizes: dict[int, int] = {c: n for c, n in rows}
        self.speakers: list[str] = [
            r[0] for r in self._query("SELECT DISTINCT speaker FROM verses ORDER BY speaker")
        ]
        self._fts_checked = False
        self._vectors: np.ndarray | None = None
        self._vector_meta: list[tuple[str, int, str]] | None = None  # (id, chapter, speaker)

    # ---------------------------------------------------------------- helpers

    def _query(self, sql: str, params: tuple = ()) -> list[tuple]:
        with self._lock:
            return self._con.execute(sql, params).fetchall()

    def _meta(self) -> dict[str, str]:
        exists = self._query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (META_TABLE,)
        )
        if not exists:
            return {}
        return dict(self._query(f"SELECT key, value FROM {META_TABLE}"))

    def _records_by_id(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        rows = self._query(f"SELECT {_VERSE_COLS} FROM verses WHERE id IN ({marks})", tuple(ids))
        return {r[0]: row_to_record(r) for r in rows}

    def _check_int(self, name: str, value, lo: int, hi: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise InvalidArgumentError(f"{name} must be an integer, got {value!r}")
        if not lo <= value <= hi:
            raise InvalidArgumentError(f"{name} must be between {lo} and {hi}, got {value}")
        return value

    def _check_chapter(self, chapter) -> int:
        return self._check_int("chapter", chapter, 1, max(self.chapter_sizes))

    def _check_filters(self, speaker, chapter, limit) -> tuple[str | None, int | None, int]:
        canon = None
        if speaker is not None:
            if not isinstance(speaker, str):
                raise InvalidArgumentError(f"speaker must be a string, got {speaker!r}")
            matches = [s for s in self.speakers if s.lower() == speaker.strip().lower()]
            if not matches:
                raise InvalidArgumentError(
                    f"unknown speaker {speaker!r}; valid speakers: {', '.join(self.speakers)}"
                )
            canon = matches[0]
        ch = self._check_chapter(chapter) if chapter is not None else None
        lim = self._check_int("limit", limit, 1, MAX_LIMIT)
        return canon, ch, lim

    def _check_query(self, query) -> str:
        if not isinstance(query, str) or not query.strip():
            raise InvalidArgumentError("query must be a non-empty string")
        return query.strip()

    @staticmethod
    def _wrap(ids_scores: list[tuple[str, float]], records: dict[str, dict], **extra) -> list[dict]:
        out = []
        for rank, (vid, score) in enumerate(ids_scores, start=1):
            item: dict = {"rank": rank, "score": round(float(score), 6)}
            for key, per_id in extra.items():
                item[key] = per_id.get(vid)
            item["verse"] = records[vid]
            out.append(item)
        return out

    # ---------------------------------------------------------------- lookups

    def get_verse(self, id: str) -> dict:
        if not isinstance(id, str):
            raise InvalidArgumentError(f"verse id must be a string like '2.47', got {id!r}")
        m = _ID_RE.match(id.strip())
        if not m:
            raise InvalidArgumentError(
                f"invalid verse id {id!r}: expected 'chapter.verse', e.g. '2.47'"
            )
        chapter, verse = int(m.group(1)), int(m.group(2))
        if chapter not in self.chapter_sizes:
            raise VerseNotFoundError(
                f"verse {id!r} does not exist: there is no chapter {chapter} "
                f"(chapters are 1-{max(self.chapter_sizes)})"
            )
        rows = self._query(
            f"SELECT {_VERSE_COLS} FROM verses WHERE chapter=? AND verse=?", (chapter, verse)
        )
        if not rows:
            raise VerseNotFoundError(
                f"verse {id!r} does not exist: chapter {chapter} has verses "
                f"1-{self.chapter_sizes[chapter]}"
            )
        return row_to_record(rows[0])

    def get_range(self, chapter: int, start: int, end: int) -> list[dict]:
        chapter = self._check_chapter(chapter)
        size = self.chapter_sizes[chapter]
        for name, value in (("start", start), ("end", end)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise InvalidArgumentError(f"{name} must be an integer, got {value!r}")
        if start > end:
            raise InvalidArgumentError(f"start ({start}) must not be greater than end ({end})")
        if start < 1 or end > size:
            raise VerseNotFoundError(
                f"range {chapter}.{start}-{chapter}.{end} is out of bounds: chapter {chapter} "
                f"has verses 1-{size}"
            )
        rows = self._query(
            f"SELECT {_VERSE_COLS} FROM verses WHERE chapter=? AND verse BETWEEN ? AND ? "
            "ORDER BY verse",
            (chapter, start, end),
        )
        return [row_to_record(r) for r in rows]

    # ---------------------------------------------------------------- keyword

    def _ensure_fts(self) -> None:
        if self._fts_checked:
            return
        meta = self._meta()
        if "fts_fingerprint" not in meta:
            raise IndexMissingError(
                "keyword index not built; run `python3 -m gita_search.index` (see README)"
            )
        if meta["fts_fingerprint"] != fingerprint(self._fts_rows()):
            raise IndexMissingError(
                "keyword index is out of date with the verses table; "
                "run `python3 -m gita_search.index`"
            )
        self._fts_checked = True

    def _fts_rows(self):
        with self._lock:
            return fts_rows(self._con)

    @staticmethod
    def fts_match_expression(query: str) -> str:
        """Plain-text query -> FTS5 expression. Each word is quoted (so FTS syntax in the input is
        treated as text), common English stopwords are dropped, and the words are OR-ed; BM25 ranks verses matching more/rarer words
        higher."""
        tokens = _TOKEN_RE.findall(query)
        if not tokens:
            raise InvalidArgumentError(f"query {query!r} contains no searchable words")
        content = [t for t in tokens if t.lower() not in STOPWORDS]
        tokens = content or tokens
        return " OR ".join('"' + t.replace('"', '""') + '"' for t in tokens)

    def _keyword_ranked(self, query: str, speaker, chapter, n: int) -> list[tuple[str, float]]:
        self._ensure_fts()
        where = [f"{FTS_TABLE} MATCH ?"]
        params: list = [self.fts_match_expression(query)]
        if speaker is not None:
            where.append("v.speaker = ?")
            params.append(speaker)
        if chapter is not None:
            where.append("v.chapter = ?")
            params.append(chapter)
        weights = ", ".join(str(w) for w in FTS_WEIGHTS)
        sql = (
            f"SELECT v.id, bm25({FTS_TABLE}, {weights}) AS s FROM {FTS_TABLE} "
            f"JOIN verses v ON v.rowid = {FTS_TABLE}.rowid WHERE {' AND '.join(where)} "
            f"ORDER BY s, v.chapter, v.verse LIMIT ?"
        )
        params.append(n)
        # SQLite's bm25() is "lower is better"; negate so higher score = better match.
        return [(vid, -s) for vid, s in self._query(sql, tuple(params))]

    def keyword_search(self, query: str, speaker: str | None = None, chapter: int | None = None,
                       limit: int = 10) -> list[dict]:
        query = self._check_query(query)
        speaker, chapter, limit = self._check_filters(speaker, chapter, limit)
        ranked = self._keyword_ranked(query, speaker, chapter, limit)
        return self._wrap(ranked, self._records_by_id([vid for vid, _ in ranked]))

    # ---------------------------------------------------------------- semantic

    def _ensure_vectors(self) -> None:
        if self._vectors is not None:
            return
        from . import embeddings

        meta = self._meta()
        if "embedding_fingerprint" not in meta:
            raise IndexMissingError(
                "embedding index not built; run `python3 -m gita_search.index` (see README)"
            )
        if meta.get("embedding_model") != embeddings.MODEL_NAME:
            raise IndexMissingError(
                f"embedding index was built with {meta.get('embedding_model')!r} but this code "
                f"uses {embeddings.MODEL_NAME!r}; run `python3 -m gita_search.index`"
            )
        with self._lock:
            current = fingerprint(embedding_rows(self._con))
        if meta["embedding_fingerprint"] != current:
            raise IndexMissingError(
                "embedding index is out of date with the verses table; "
                "run `python3 -m gita_search.index`"
            )
        dim = int(meta["embedding_dim"])
        rows = self._query(
            f"SELECT v.id, v.chapter, v.speaker, e.vector FROM {EMB_TABLE} e "
            "JOIN verses v ON v.id = e.id ORDER BY v.rowid"
        )
        if len(rows) != sum(self.chapter_sizes.values()):
            raise IndexMissingError(
                "embedding index is incomplete; run `python3 -m gita_search.index`"
            )
        self._vector_meta = [(r[0], r[1], r[2]) for r in rows]
        self._vectors = np.vstack([np.frombuffer(r[3], dtype=np.float32, count=dim) for r in rows])

    def _semantic_ranked(self, query: str, speaker, chapter, n: int) -> list[tuple[str, float]]:
        from . import embeddings

        self._ensure_vectors()
        assert self._vectors is not None and self._vector_meta is not None
        qvec = embeddings.embed_query(query)
        scores = self._vectors @ qvec
        mask = np.array(
            [(speaker is None or s == speaker) and (chapter is None or c == chapter)
             for _, c, s in self._vector_meta]
        )
        idx = np.flatnonzero(mask)
        # stable sort keeps canonical verse order for equal scores
        order = idx[np.argsort(-scores[idx], kind="stable")][:n]
        return [(self._vector_meta[i][0], float(scores[i])) for i in order]

    def semantic_search(self, query: str, speaker: str | None = None, chapter: int | None = None,
                        limit: int = 10) -> list[dict]:
        query = self._check_query(query)
        speaker, chapter, limit = self._check_filters(speaker, chapter, limit)
        ranked = self._semantic_ranked(query, speaker, chapter, limit)
        return self._wrap(ranked, self._records_by_id([vid for vid, _ in ranked]))

    # ---------------------------------------------------------------- hybrid

    @staticmethod
    def _rrf(rankings: list[dict[str, int]]) -> list[tuple[str, float]]:
        """Reciprocal rank fusion of several {verse id: rank} maps, best first; ties keep
        canonical verse order."""
        fused: dict[str, float] = {}
        for ranks in rankings:
            for vid, r in ranks.items():
                fused[vid] = fused.get(vid, 0.0) + 1.0 / (RRF_K + r)
        return sorted(fused.items(), key=lambda kv: (-kv[1], _verse_key(kv[0])))

    def _hybrid_ranked(self, query: str, speaker, chapter, depth: int):
        """Keyword + semantic fused for one query: (ranked [(id, score)], kw_rank, sem_rank)."""
        try:
            kw = self._keyword_ranked(query, speaker, chapter, depth)
        except InvalidArgumentError:
            kw = []  # e.g. punctuation-only query: no keyword signal, semantic still applies
        sem = self._semantic_ranked(query, speaker, chapter, depth)
        kw_rank = {vid: r for r, (vid, _) in enumerate(kw, start=1)}
        sem_rank = {vid: r for r, (vid, _) in enumerate(sem, start=1)}
        return self._rrf([kw_rank, sem_rank]), kw_rank, sem_rank

    def _rewrite_enabled(self, rewrite: bool | None) -> bool:
        if rewrite is None:
            return self.rewrite_default
        return bool(rewrite)

    def _rewrites(self, query: str, rewriter, context: list[str] | None = None) -> list[str]:
        from .rewrite import clean_rewrites, default_rewriter

        rewriter = rewriter or self.rewriter
        if rewriter is None:
            rewriter = self.rewriter = default_rewriter()
        # `context` (recent conversation messages) is passed only when there is some, so any
        # plain `str -> list[str]` callable still works as a rewriter.
        out = rewriter(query, context=context) if context else rewriter(query)
        return clean_rewrites(query, list(out))

    def plan(self, query: str, speaker: str | None = None, chapter: int | None = None, *,
             rewrite: bool | None = None, rewriter=None, route: bool = True,
             detect_filters: bool = True, context: list[str] | None = None) -> dict:
        """How hybrid_search will handle `query`, without searching:
        {"route": "reference" | "search", "refs", "speaker", "chapter", "detected", "queries"}.
        Explicit speaker/chapter arguments win over ones detected in the text."""
        query = self._check_query(query)
        speaker, chapter, _ = self._check_filters(speaker, chapter, 10)
        parsed = parse_query(query, max(self.chapter_sizes))
        if route and parsed.refs:
            return {"route": "reference", "refs": [str(r) for r in parsed.refs],
                    "speaker": None, "chapter": None, "detected": {}, "queries": []}
        detected: dict = {}
        if detect_filters:
            if speaker is None and parsed.speaker is not None:
                speaker = detected["speaker"] = parsed.speaker
            if chapter is None and parsed.chapter is not None:
                chapter = detected["chapter"] = parsed.chapter
        queries = [query]
        rewrite_error = None
        if self._rewrite_enabled(rewrite):
            try:
                queries += self._rewrites(query, rewriter, context)
            except GitaError as e:  # RewriteError
                if rewrite is not None:
                    raise
                rewrite_error = str(e)
                log.warning("query rewriting failed, searching the original query only: %s", e)
        p = {"route": "search", "refs": [], "speaker": speaker, "chapter": chapter,
             "detected": detected, "queries": queries}
        if rewrite_error:
            p["rewrite_error"] = rewrite_error
        return p

    def _reference_results(self, refs: list[str]) -> list[dict]:
        """Every verse the references name, in the order named (no limit below MAX_LIMIT)."""
        records: dict[str, dict] = {}
        for ref in refs:
            ch, _, verses = ref.partition(".")
            start, _, end = verses.partition("-")
            if end:
                for rec in self.get_range(int(ch), int(start), int(end)):
                    records.setdefault(rec["id"], rec)
            else:
                rec = self.get_verse(ref)
                records.setdefault(rec["id"], rec)
        ids = list(records)[:MAX_LIMIT]
        out = self._wrap([(vid, 1.0) for vid in ids], records, keyword_rank={}, semantic_rank={})
        for item in out:
            item["route"] = "reference"
        return out

    def hybrid_search(self, query: str, speaker: str | None = None, chapter: int | None = None,
                      limit: int = 10, *, rewrite: bool | None = None, rewriter=None,
                      route: bool = True, detect_filters: bool = True,
                      context: list[str] | None = None) -> list[dict]:
        """Hybrid search with query understanding:

        1. A verse reference ("2.47", "BG 2:22", "chapter 4 verse 7", "verses 62 and 63 of
           chapter 2") is answered with get_verse / get_range; no search runs.
        2. A speaker in a speaking role ("what does Arjuna ask") or a single named chapter becomes
           a filter, unless the caller passed one. If the detected filters match nothing, the
           search runs again without them.
        3. With rewrite on, an LLM rewrites the query into 3-5 Gita-vocabulary queries; the
           original and each rewrite are searched and fused by reciprocal rank fusion.
        """
        query = self._check_query(query)
        _, _, limit = self._check_filters(speaker, chapter, limit)
        p = self.plan(query, speaker, chapter, rewrite=rewrite, rewriter=rewriter, route=route,
                      detect_filters=detect_filters, context=context)
        if p["route"] == "reference":
            return self._reference_results(p["refs"])
        results = self._search_queries(p["queries"], p["speaker"], p["chapter"], limit)
        if not results and p["detected"]:
            explicit_speaker = None if "speaker" in p["detected"] else p["speaker"]
            explicit_chapter = None if "chapter" in p["detected"] else p["chapter"]
            results = self._search_queries(p["queries"], explicit_speaker, explicit_chapter, limit)
        return results

    def _search_queries(self, queries: list[str], speaker, chapter, limit: int) -> list[dict]:
        depth = max(50, limit * 5)
        speaker, chapter, _ = self._check_filters(speaker, chapter, limit)
        if len(queries) == 1:
            order, kw_rank, sem_rank = self._hybrid_ranked(queries[0], speaker, chapter, depth)
            order = order[:limit]
            records = self._records_by_id([vid for vid, _ in order])
            return self._wrap(order, records, keyword_rank=kw_rank, semantic_rank=sem_rank)
        per_query: list[dict[str, int]] = []
        kw_rank = sem_rank = {}
        for i, q in enumerate(queries):
            order, kw, sem = self._hybrid_ranked(q, speaker, chapter, depth)
            top = order[:max(REWRITE_FUSION_DEPTH, limit)]
            per_query.append({vid: r for r, (vid, _) in enumerate(top, start=1)})
            if i == 0:
                kw_rank, sem_rank = kw, sem
        order = self._rrf(per_query)[:limit]
        records = self._records_by_id([vid for vid, _ in order])
        query_ranks = {
            vid: {q: ranks[vid] for q, ranks in zip(queries, per_query, strict=True) if vid in ranks}
            for vid, _ in order
        }
        return self._wrap(order, records, keyword_rank=kw_rank, semantic_rank=sem_rank,
                          query_ranks=query_ranks)


def _verse_key(vid: str) -> tuple[int, int]:
    ch, _, v = vid.partition(".")
    return int(ch), int(v)
