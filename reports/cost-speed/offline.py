#!/usr/bin/env python3
"""Offline checks on the profiling run's transcripts (no model calls).

    python3 reports/cost-speed/offline.py --profile reports/cost-speed/profile-A1.json \
        --key <answer_key.json> --out reports/cost-speed/offline-A1.json

1. Tool result anatomy: characters per field across every tool result the agent got, and how
   much of it repeats something the agent had already been sent in the same answer (same verse
   again, same context sentence again).
2. Query rewriting inside agent searches: every hybrid_search the agent ran is re-run locally
   with rewriting OFF (same query, filters and limit). Compared with what the agent actually saw
   (rewriting ON, from the transcript): overlap, and whether the verses the answer cited, and the
   answer key's must-have verses, would still have been in that search's results.
3. Round anatomy: what each round did (search / read / both), so the rounds that a prefetch or a
   softer checklist would remove can be counted.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
os.environ["GITA_REWRITE"] = "0"
from gita_search import GitaSearch  # noqa: E402
from gita_search.lean import lean_results  # noqa: E402

SEARCH = {"hybrid_search", "keyword_search", "semantic_search"}
READ = {"get_verse", "get_range"}


def tool_results(path: Path) -> dict[str, tuple[str, dict, str]]:
    """tool_use_id -> (name, input, result text) for one transcript."""
    uses: dict[str, tuple[str, dict]] = {}
    out: dict[str, tuple[str, dict, str]] = {}
    for line in path.read_text().splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "assistant":
            for c in (d.get("message") or {}).get("content") or []:
                if c.get("type") == "tool_use":
                    uses[c["id"]] = (str(c["name"]).removeprefix("mcp__gita__"), c.get("input") or {})
        elif d.get("type") == "user":
            for c in (d.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("tool_use_id") in uses:
                    content = c.get("content")
                    txt = "".join(x.get("text", "") for x in content if isinstance(x, dict)) \
                        if isinstance(content, list) else str(content or "")
                    out[c["tool_use_id"]] = (*uses[c["tool_use_id"]], txt)
    return out


def records(txt: str) -> list[dict]:
    try:
        v = json.loads(txt)
    except ValueError:
        return []
    if isinstance(v, dict) and "result" in v:  # MCP structured wrapper
        v = v["result"]
    if isinstance(v, dict):
        v = [v]
    return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--calls", required=True)
    ap.add_argument("--key")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    prof = json.loads(Path(a.profile).read_text())
    key = {}
    if a.key:
        k = json.loads(Path(a.key).read_text())
        for q in (k["questions"] if isinstance(k, dict) and "questions" in k else k):
            key[q["id"]] = set(q.get("must_have") or [])
    calls = [json.loads(x) for x in Path(a.calls).read_text().splitlines() if x.strip()]
    qtext = {r["id"]: r["question"] for r in prof["answers"]}
    by_text = sorted(qtext.items(), key=lambda kv: -len(kv[1]))
    transcripts: dict[str, list[Path]] = defaultdict(list)
    for c in sorted(calls, key=lambda c: c["t"]):
        if c["kind"].startswith("agent") and c.get("transcript"):
            for qid, t in by_text:
                if t.strip() in (c["prompt"] or ""):
                    transcripts[qid].append(Path(c["transcript"]))
                    break
    gs = GitaSearch(rewrite=False)

    field_chars: Counter = Counter()
    total_chars = 0
    repeat_verse_chars = 0
    repeat_context_chars = 0
    per_tool_chars: Counter = Counter()
    per_tool_n: Counter = Counter()
    rw = []
    for r in prof["answers"]:
        seen_ids: set[str] = set()
        seen_ctx: set[str] = set()
        for path in transcripts.get(r["id"], []):
            if not path.exists():
                continue
            for _, (name, inp, txt) in tool_results(path).items():
                total_chars += len(txt)
                per_tool_chars[name] += len(txt)
                per_tool_n[name] += 1
                for rec in records(txt):
                    for f, v in rec.items():
                        field_chars[f] += len(json.dumps(v, ensure_ascii=False)) + len(f) + 4
                    vid = rec.get("id")
                    size = len(json.dumps(rec, ensure_ascii=False))
                    if vid in seen_ids:
                        repeat_verse_chars += size
                    elif rec.get("context") in seen_ctx:
                        repeat_context_chars += len(json.dumps(rec.get("context"), ensure_ascii=False))
                    seen_ids.add(vid)
                    seen_ctx.add(rec.get("context"))
                if name == "hybrid_search":
                    on_ids = [x.get("id") for x in records(txt)]
                    try:
                        off = lean_results(gs.hybrid_search(inp.get("query", ""), speaker=inp.get("speaker"),
                                                            chapter=inp.get("chapter"), limit=int(inp.get("limit") or 10),
                                                            rewrite=False))
                        off_ids = [x["id"] for x in off]
                    except Exception as e:  # noqa: BLE001
                        off_ids = []
                        print("rerun failed", r["id"], inp, e, file=sys.stderr)
                    rw.append({"qid": r["id"], "query": inp.get("query"), "on": on_ids, "off": off_ids})
    # cited ids per answer, from the run file
    run = json.loads(Path(prof["run"]).read_text())
    cited_by = {q["id"]: set(re.findall(r"\{\{(?:verse|quote):(\d+\.\d+)", q["run_b"].get("answer") or ""))
                | {f"{m[0]}.{v}" for m in re.findall(r"\{\{verse:(\d+)\.(\d+)-\d+\.(\d+)\}\}", q["run_b"].get("answer") or "")
                   for v in range(int(m[1]), int(m[2]) + 1)}
                for q in run["questions"]}
    # per search: of the ids this search surfaced that the answer cited, how many are also in the no-rewrite results
    lost_cited = kept_cited = 0
    lost_must = kept_must = 0
    overlap = []
    per_q_union_on: dict[str, set] = defaultdict(set)
    per_q_union_off: dict[str, set] = defaultdict(set)
    for s in rw:
        on, off = set(s["on"]), set(s["off"])
        if on:
            overlap.append(len(on & off) / len(on))
        per_q_union_on[s["qid"]] |= on
        per_q_union_off[s["qid"]] |= off
        c = on & cited_by.get(s["qid"], set())
        kept_cited += len(c & off)
        lost_cited += len(c - off)
        mh = on & key.get(s["qid"], set())
        kept_must += len(mh & off)
        lost_must += len(mh - off)
    q_lost_must = {}
    for qid, on in per_q_union_on.items():
        mh = on & key.get(qid, set())
        miss = sorted(mh - per_q_union_off[qid])
        if miss:
            q_lost_must[qid] = miss

    # round anatomy
    kinds: Counter = Counter()
    for r in prof["answers"]:
        for rd in r["rounds"]:
            names = {t["name"] for t in rd["tools"]}
            if not names:
                k = "answer" if rd["call"] in ("agent", "direct") else f"{rd['call']} answer"
            elif names <= READ:
                k = "read only"
            elif names <= SEARCH:
                k = "search only"
            else:
                k = "search + read"
            kinds[(rd["call"], k)] += 1
    out = {
        "tool_results": {"total_chars": total_chars, "per_tool_chars": dict(per_tool_chars), "per_tool_calls": dict(per_tool_n),
                         "field_chars": dict(field_chars.most_common()), "repeat_verse_chars": repeat_verse_chars,
                         "repeat_context_chars": repeat_context_chars},
        "rewrite_off": {"searches": len(rw), "mean_overlap_top_k": round(sum(overlap) / max(1, len(overlap)), 3),
                        "cited_from_search_kept": kept_cited, "cited_from_search_lost": lost_cited,
                        "must_have_from_search_kept": kept_must, "must_have_from_search_lost": lost_must,
                        "questions_losing_a_must_have_from_all_searches": q_lost_must, "searches": rw},
        "round_kinds": {f"{a_}|{b_}": n for (a_, b_), n in kinds.most_common()},
    }
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: (v if k != "rewrite_off" else {kk: vv for kk, vv in v.items() if kk != "searches"})
                      for k, v in out.items()}, indent=1))


if __name__ == "__main__":
    main()
