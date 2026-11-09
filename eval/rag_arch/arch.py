"""RAG architecture comparison: retrievers and answer generators over the same 50-question benchmark.

Every LLM call goes through the Claude Code CLI (`claude -p`, no tools), like the earlier CLI evals,
so costs are the CLI's reported `total_cost_usd` (1-hour cache writes) and comparable with
`eval/model-compare.md`'s "with the CLI's 1-hour cache writes" row.

Retrievers (each returns a ranked list of verse ids; scored as Run A: hit@5, hit@10, recall@10):
  bm25           SQLite FTS5 keyword search only
  dense          bge-small-en-v1.5 embeddings only
  hybrid         keyword + dense, reciprocal rank fusion; no routing, no rewriting
  hybrid_route   + verse-reference routing and speaker/chapter filters (= GitaSearch, rewrite off)
  multiquery     + LLM query rewriting into 3-5 Besant-vocabulary queries, RRF-fused
                 (= the production retriever behind the agent's hybrid_search tool)
  hyde           routing + HyDE: the LLM writes two hypothetical Besant-style verses, which are
                 searched alongside the question and fused
  rerank         multiquery top 30 -> LLM listwise rerank -> top 10
  longctx_select no retriever: the LLM reads all 700 verses and picks the relevant ids

Generators (each produces a placeholder answer that goes through agent.runner.answer: the same
validator, one retry with feedback, and renderer as the agentic pipeline; scored as Run B):
  naive_rag      hybrid top 5 -> one generation call
  advanced_rag   rerank top 8 (+ the neighbouring verses as context) -> one generation call
  crag           multiquery top 10 -> LLM grader (keeps relevant verses, names missing aspects and
                 writes follow-up queries) -> follow-up searches -> generation  (Corrective RAG)
  long_context   all 700 verses in the (cached) system prompt -> one generation call (no retrieval)
  longctx_rag    longctx_select top 8 (+ neighbours) -> one generation call: the LLM reads the whole
                 Gita to pick verses, then answers from just those (select-then-answer)
  agentic        the production agent: ClaudeCLIAgent with the gita MCP tools, unchanged
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from agent.prompt import SYSTEM_PROMPT as AGENT_PROMPT
from gita_search.core import GitaSearch

ROOT = Path(__file__).resolve().parents[2]
MODEL = "claude-opus-5-5"
GITA = json.loads((ROOT / "data" / "gita.json").read_text())
BY_ID = {v["id"]: v for v in GITA}
ORDER = [v["id"] for v in GITA]


# ------------------------------------------------------------------ LLM call through the CLI
class LLMError(RuntimeError):
    pass


def llm(message: str, system: str, *, effort: str = "medium", schema: dict | None = None,
        model: str = MODEL, tries: int = 3, timeout: int = 600) -> dict:
    """One `claude -p` call with no tools. Returns {text, data, cost_usd, seconds, tokens}."""
    last = None
    for _ in range(tries):
        t0 = time.time()
        with tempfile.TemporaryDirectory(prefix="rag-arch-") as tmp:
            sp = Path(tmp) / "system.txt"  # the long-context prompts are ~120 KB, near the argv limit
            sp.write_text(system)
            cmd = ["claude", "-p", message, "--model", model, "--system-prompt-file", str(sp),
                   "--tools", "", "--setting-sources", "", "--effort", effort,
                   "--output-format", "json", "--no-session-persistence"]
            if schema:
                cmd += ["--json-schema", json.dumps(schema)]
            try:
                p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=timeout,
                                   stdin=subprocess.DEVNULL)
            except (OSError, subprocess.TimeoutExpired) as e:
                last = str(e)
                continue
        try:
            out = json.loads(p.stdout)
            if out.get("is_error"):
                raise LLMError(str(out.get("result"))[:300])
            u = out.get("usage") or {}
            data = None
            if schema:
                data = out.get("structured_output")
                if data is None:
                    data = json.loads(out["result"])
            return {"text": out.get("result") or "", "data": data,
                    "cost_usd": float(out.get("total_cost_usd") or 0),
                    "seconds": round(time.time() - t0, 2),
                    "tokens": {k: int(u.get(k) or 0) for k in
                               ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                "cache_creation_input_tokens")}}
        except Exception as e:  # noqa: BLE001 - retry on anything unparseable
            last = f"{e}: {p.stdout[-300:]} {p.stderr[-300:]}"
            time.sleep(3)
    raise LLMError(f"claude CLI failed: {last}")


class Meter:
    """Sums cost/time/tokens of the LLM calls made for one question and one architecture."""

    def __init__(self):
        self.calls, self.cost_usd, self.llm_seconds = 0, 0.0, 0.0
        self.tokens: dict[str, int] = {}

    def add(self, r: dict) -> dict:
        self.calls += 1
        self.cost_usd += r["cost_usd"]
        self.llm_seconds += r["seconds"]
        for k, v in r["tokens"].items():
            self.tokens[k] = self.tokens.get(k, 0) + v
        return r

    def as_dict(self) -> dict:
        return {"llm_calls": self.calls, "cost_usd": round(self.cost_usd, 6),
                "llm_seconds": round(self.llm_seconds, 2), "tokens": self.tokens}


# ------------------------------------------------------------------ verse formatting
def verse_line(vid: str, with_context: bool = True) -> str:
    v = BY_ID[vid]
    who = f"{v['speaker']} to {v['addressee']}" if v.get("addressee") else v["speaker"]
    s = f"[{vid}] ({who}) {v['translation']}"
    if with_context and v.get("context"):
        s += f"\n    context: {v['context']}"
    return s


def neighbours(vid: str, n: int = 1) -> list[str]:
    i = ORDER.index(vid)
    ch = BY_ID[vid]["chapter"]
    return [ORDER[j] for j in range(max(0, i - n), min(len(ORDER), i + n + 1))
            if j != i and BY_ID[ORDER[j]]["chapter"] == ch]


CORPUS = "\n".join(verse_line(vid, with_context=False) for vid in ORDER)


# ------------------------------------------------------------------ retrievers
_local = threading.local()


def gs() -> GitaSearch:
    """One GitaSearch (SQLite connection) per thread."""
    if not hasattr(_local, "gs"):
        _local.gs = GitaSearch(rewrite=False)
    return _local.gs


def ids(results: list[dict]) -> list[str]:
    return [r["verse"]["id"] for r in results]


class Rewriter:
    """The production query rewriter (gita_search.rewrite SYSTEM_PROMPT, low effort), through `llm`
    so its cost is metered. Cached per question so multiquery / rerank / crag share one rewrite."""

    def __init__(self):
        from gita_search.rewrite import SYSTEM_PROMPT, _SCHEMA, clean_rewrites, rewrite_message
        self.system, self.schema, self.clean, self.msg = SYSTEM_PROMPT, _SCHEMA, clean_rewrites, rewrite_message
        self.cache: dict[str, list[str]] = {}
        self.lock = threading.Lock()

    def __call__(self, query: str, meter: Meter | None = None) -> list[str]:
        with self.lock:
            if query in self.cache:
                return list(self.cache[query])
        r = llm(self.msg(query), self.system, effort="low", schema=self.schema)
        if meter:
            meter.add(r)
        out = self.clean(query, r["data"]["queries"])
        with self.lock:
            self.cache[query] = out
        return list(out)


REWRITER = Rewriter()

HYDE_SYSTEM = """\
You help search the Bhagavad Gita in Annie Besant's 1922 English translation. Given a question, \
write two short hypothetical passages (1-3 sentences each) that read like verses of that \
translation and that would answer the question: archaic, Besant-style wording ("Thy", "the \
embodied", "the fruit of action", "wrath", "equal-minded"), spoken by Krishna unless the question \
is about another speaker. They are search probes, not quotations: do not reproduce real verses \
from memory and do not cite verse numbers."""
HYDE_SCHEMA = {"type": "object", "properties": {"passages": {"type": "array", "items": {"type": "string"}}},
               "required": ["passages"], "additionalProperties": False}

RERANK_SYSTEM = """\
You rank Bhagavad Gita verses (Annie Besant's 1922 translation) by how directly each one answers \
a question. You get the question and candidate verses, each with its id. Return the ids of the \
verses that bear on the question, most relevant first, at most 10. Put the verse a reader would \
most expect to see first. Leave out verses that are only loosely related. For a question the Gita \
does not address, return the few closest verses (or none)."""
RANK_SCHEMA = {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}}},
               "required": ["ids"], "additionalProperties": False}

SELECT_SYSTEM = """\
You find verses in the Bhagavad Gita. Below is every verse of Annie Besant's 1922 English \
translation, one per line: [chapter.verse] (speaker to addressee) translation.

Given a question, return the ids of the verses that bear on it, most relevant first, at most 10. \
For a question about a specific verse number, return that verse first. Put the verse a reader \
would most expect to see first; leave out loosely related verses. Use only ids from the list.

""" + CORPUS


def clean_ids(xs: list[str]) -> list[str]:
    out = []
    for x in xs:
        m = re.search(r"(\d{1,2})\.(\d{1,3})", str(x))
        if m:
            vid = f"{int(m.group(1))}.{int(m.group(2))}"
            if vid in BY_ID and vid not in out:
                out.append(vid)
    return out


def r_bm25(q: str, m: Meter) -> list[str]:
    try:
        return ids(gs().keyword_search(q, limit=10))
    except Exception:  # noqa: BLE001 - no keyword match expression
        return []


def r_dense(q: str, m: Meter) -> list[str]:
    return ids(gs().semantic_search(q, limit=10))


def r_hybrid(q: str, m: Meter, limit: int = 10) -> list[str]:
    return ids(gs().hybrid_search(q, limit=limit, rewrite=False, route=False, detect_filters=False))


def r_hybrid_route(q: str, m: Meter) -> list[str]:
    return ids(gs().hybrid_search(q, limit=10, rewrite=False))


def r_multiquery(q: str, m: Meter, limit: int = 10) -> list[str]:
    return ids(gs().hybrid_search(q, limit=limit, rewrite=True, rewriter=lambda x: REWRITER(x, m)))


def r_hyde(q: str, m: Meter) -> list[str]:
    def hyde(x: str) -> list[str]:
        return m.add(llm(f"Question: {x}", HYDE_SYSTEM, effort="low", schema=HYDE_SCHEMA))["data"]["passages"][:3]
    return ids(gs().hybrid_search(q, limit=10, rewrite=True, rewriter=hyde))


def r_rerank(q: str, m: Meter) -> list[str]:
    cands = r_multiquery(q, m, limit=30)
    if len(cands) <= 3:  # reference route: nothing to rerank
        return cands[:10]
    msg = "Candidates:\n" + "\n".join(verse_line(v) for v in cands) + f"\n\nQuestion: {q}"
    ranked = clean_ids(m.add(llm(msg, RERANK_SYSTEM, effort="low", schema=RANK_SCHEMA))["data"]["ids"])
    ranked = [v for v in ranked if v in cands]
    return (ranked + [v for v in cands if v not in ranked])[:10] if ranked else cands[:10]


def r_longctx_select(q: str, m: Meter) -> list[str]:
    return clean_ids(m.add(llm(f"Question: {q}", SELECT_SYSTEM, effort="low", schema=RANK_SCHEMA))["data"]["ids"])[:10]


RETRIEVERS = {"bm25": r_bm25, "dense": r_dense, "hybrid": r_hybrid, "hybrid_route": r_hybrid_route,
              "multiquery": r_multiquery, "hyde": r_hyde, "rerank": r_rerank,
              "longctx_select": r_longctx_select}


# ------------------------------------------------------------------ generators
def _generator_prompt() -> str:
    """The agent's own answer rules (placeholders, stored text, answer structure) with the tool parts
    swapped for "the verses are given to you", so only the retrieval architecture differs."""
    p = AGENT_PROMPT
    cite = p[p.index("# Citing verses"):p.index("# Before you answer")]
    struct = p[p.index("# Answer structure"):]
    cite = cite.replace("Only cite verse ids you have seen in a tool result.",
                        "Only cite verse ids that appear in the verses given to you.")
    cite = cite.replace("as the tool returned\n                            it",
                        "as it is given to\n                            you")
    cite = re.sub(r"# Stored text: never discuss its problems in the answer.*", "", cite, flags=re.S)
    stored = ("# Stored text\n\nNever correct the stored text or mention typos, misprints or any problem "
              "with the text or the data in your answer. Cite verses with placeholders exactly as given.\n\n")
    head = ("You answer questions about the Bhagavad Gita from verses given to you: Annie Besant's 1922 "
            "English translation of each verse with its id (chapter.verse), speaker and addressee, and a "
            "one-sentence context. {SOURCE}\n\n")
    return head + cite + stored + struct


GEN_BASE = _generator_prompt()
GEN_RETRIEVED = GEN_BASE.replace("{SOURCE}", (
    "The verses come from a search over the whole Gita for this question; they may include verses that "
    "don't bear on it, and if none do, the Gita may not address the question. Neighbouring verses, when "
    "given, are for your understanding only."))
GEN_LONGCTX = GEN_BASE.replace("{SOURCE}", (
    "Every one of the 700 verses is listed below, one per line: [chapter.verse] (speaker to addressee) "
    "translation. Find the relevant verses yourself.")) + "\n# All 700 verses\n\n" + CORPUS


class Generator:
    """An `agent.runner.Agent` (prompt -> placeholder answer) that answers from fixed evidence.
    The runner calls it with the question and, if the validator rejects the answer, with the retry
    prompt; the evidence is sent both times. Reports cost in `last_call` like ClaudeCLIAgent."""

    def __init__(self, system: str, evidence: str, meter: Meter):
        self.system, self.evidence, self.meter = system, evidence, meter
        self.last_call: dict | None = None

    def __call__(self, prompt: str) -> str:
        msg = (self.evidence + "\n\n" if self.evidence else "") + prompt
        r = self.meter.add(llm(msg, self.system, effort="medium"))
        self.last_call = {"cost_usd": r["cost_usd"], "seconds": r["seconds"], "tokens": r["tokens"],
                          "tool_calls": [], "tool_rounds": 0}
        return r["text"]


def evidence_block(main: list[str], context: list[str] | None = None) -> str:
    s = "Retrieved verses:\n" + ("\n".join(verse_line(v) for v in main) if main else "(none)")
    if context:
        s += "\n\nNeighbouring verses (context only):\n" + "\n".join(verse_line(v) for v in context)
    return s


CRAG_SYSTEM = """\
You check search results for a question about the Bhagavad Gita (Annie Besant's 1922 translation). \
You get the question and retrieved verses. Return:
- relevant: ids of the retrieved verses that really bear on the question (most relevant first);
- missing: parts of the question the relevant verses don't cover (empty if covered);
- queries: up to 3 new search queries, in Besant's vocabulary, for the missing parts (empty if \
nothing is missing). If the Gita probably doesn't address the question at all, leave missing and \
queries empty."""
CRAG_SCHEMA = {"type": "object", "properties": {
    "relevant": {"type": "array", "items": {"type": "string"}},
    "missing": {"type": "array", "items": {"type": "string"}},
    "queries": {"type": "array", "items": {"type": "string"}}},
    "required": ["relevant", "missing", "queries"], "additionalProperties": False}


def g_evidence(arch: str, q: str, m: Meter, retrieved: dict[str, list[str]]) -> tuple[str, str, dict]:
    """(system prompt, evidence, extra trace) for one generator architecture."""
    if arch == "naive_rag":
        top = retrieved.get("hybrid") or r_hybrid(q, m)
        return GEN_RETRIEVED, evidence_block(top[:5]), {"evidence_ids": top[:5]}
    if arch == "advanced_rag":
        top = (retrieved.get("rerank") or r_rerank(q, m))[:8]
        ctx = [n for v in top for n in neighbours(v) if n not in top]
        ctx = list(dict.fromkeys(ctx))
        return GEN_RETRIEVED, evidence_block(top, ctx), {"evidence_ids": top, "context_ids": ctx}
    if arch == "crag":
        top = retrieved.get("multiquery") or r_multiquery(q, m)
        msg = evidence_block(top) + f"\n\nQuestion: {q}"
        g = m.add(llm(msg, CRAG_SYSTEM, effort="low", schema=CRAG_SCHEMA))["data"]
        keep = [v for v in clean_ids(g["relevant"]) if v in top]
        extra: list[str] = []
        for fq in g["queries"][:3]:
            try:
                for v in ids(gs().hybrid_search(fq, limit=5, rewrite=False)):
                    if v not in keep and v not in extra:
                        extra.append(v)
            except Exception:  # noqa: BLE001
                pass
        ev = keep + extra
        return GEN_RETRIEVED, evidence_block(ev), {"evidence_ids": ev, "graded_relevant": keep,
                                                   "missing": g["missing"], "followup_queries": g["queries"]}
    if arch == "longctx_rag":
        top = (retrieved.get("longctx_select") or r_longctx_select(q, m))[:8]
        ctx = list(dict.fromkeys(n for v in top for n in neighbours(v) if n not in top))
        return GEN_RETRIEVED, evidence_block(top, ctx), {"evidence_ids": top, "context_ids": ctx}
    if arch == "long_context":
        return GEN_LONGCTX, "", {"evidence_ids": ORDER}
    raise KeyError(arch)


GENERATORS = ["naive_rag", "advanced_rag", "crag", "long_context", "longctx_rag", "agentic"]
