import json, re, sys, subprocess, unicodedata
SP = sys.argv[1]
qs = json.load(open("eval/questions.json"))
run_a = {r["id"]: r for r in json.load(open(f"{SP}/run_a.json"))}
verses = {v["id"]: v for v in json.load(open("data/gita.json"))}
instr = open(f"{SP}/instr.txt").read()
def norm(s): return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip().strip('"“”').lower()
def ids_in(obj, acc):
    if isinstance(obj, dict):
        if isinstance(obj.get("id"), str) and obj["id"] in verses and "chapter" in obj: acc.append(obj["id"])
        for v in obj.values(): ids_in(v, acc)
    elif isinstance(obj, list):
        for v in obj: ids_in(v, acc)
def uniq(xs):
    seen=[]; [seen.append(x) for x in xs if x not in seen]; return seen
per_q = []
for q in qs:
    calls, retrieved, answer, meta = [], [], None, {}
    pending = {}
    for line in open(f"{SP}/runb/{q['id']}.jsonl"):
        d = json.loads(line)
        if d.get("type") == "assistant":
            for c in d["message"]["content"]:
                if c.get("type") == "tool_use":
                    call = {"tool": c["name"].removeprefix("mcp__gita__"), "input": c["input"], "is_error": False, "returned_ids": []}
                    pending[c["id"]] = call; calls.append(call)
        elif d.get("type") == "user" and isinstance(d["message"]["content"], list):
            for c in d["message"]["content"]:
                if c.get("type") == "tool_result" and c["tool_use_id"] in pending:
                    call = pending[c["tool_use_id"]]
                    call["is_error"] = bool(c.get("is_error"))
                    content = c["content"]
                    texts = [content] if isinstance(content, str) else [x.get("text", "") for x in content if isinstance(x, dict)]
                    acc = []
                    for t in texts:
                        try: ids_in(json.loads(t), acc)
                        except Exception:
                            if call["is_error"]: call["error"] = t[:500]
                    call["returned_ids"] = uniq(acc); retrieved += acc
        elif d.get("type") == "result":
            answer = d.get("result"); meta = {"num_turns": d.get("num_turns"), "duration_ms": d.get("duration_ms"), "cost_usd": d.get("total_cost_usd")}
    cited = uniq([m for m in re.findall(r"(?<![\d.])(\d{1,2}\.\d{1,2})(?![\d.]*\d)", answer or "") if m in verses])
    # quoted text: blockquote lines and "double-quoted" spans of >= 4 words
    quotes = [l.lstrip("> ").strip() for l in (answer or "").splitlines() if l.startswith(">")]
    quotes += [m for m in re.findall(r"[\"“]([^\"”\n]{20,})[\"”]", answer or "") if not re.match(r"^\s*[.,;:)]", m)]
    quoted = []
    for qt in uniq([x.strip().strip('"“”').strip() for x in quotes if x.strip()]):
        n = norm(qt); n = re.sub(r"^\*\*[\d.]+\*\*:?\s*", "", n)
        key = n.strip("*. |।॥")
        match = [{"id": vid, "field": f} for vid in uniq(retrieved) for f in ("translation","transliteration","sanskrit")
                 if key and key in norm(verses[vid][f])]
        quoted.append({"text": qt, "exact_substring_of": match})
    per_q.append({"id": q["id"], "type": q["type"], "question": q["question"],
        "run_a": {"top10": run_a[q["id"]]["top10"], "scores": run_a[q["id"]]["scores"]},
        "run_b": {"tool_call_count": len(calls), "tool_calls": calls, "retrieved_ids": uniq(retrieved),
                  "cited_ids": cited, "answer": answer, "quoted_text": quoted, **meta}})
commit = {k: subprocess.check_output(["git","rev-parse",v]).decode().strip() for k,v in
  {"eval_branch_base": "HEAD", "pr1_gita_db (claude/adoring-allen-tc869z)": "origin/claude/adoring-allen-tc869z",
   "pr2_questions (claude/trusting-wozniak-x31gst)": "origin/claude/trusting-wozniak-x31gst",
   "pr3_search (claude/exciting-mendel-bb4j7t)": "origin/claude/exciting-mendel-bb4j7t",
   "default_branch (claude/nice-gauss-v4ihwi)": "origin/claude/nice-gauss-v4ihwi"}.items()}
out = {"run_date": "2026-11-01",
  "commits": commit,
  "code_note": "No main branch exists. Run on a merge of PR #3 (search tools, stacked on PR #1 data) and PR #2 (questions) into the default branch; eval-key branch / answer key never fetched or read. Not scored.",
  "settings": {
    "questions_file": "eval/questions.json", "question_count": len(qs),
    "run_a": {"tool": "hybrid_search", "args": {"limit": 10, "speaker": None, "chapter": None},
              "invocation": "gita_search.core.GitaSearch().hybrid_search (same function the MCP tool wraps)",
              "fusion": "RRF k=60 over keyword (FTS5 BM25) and semantic (BAAI/bge-small-en-v1.5) rankings, depth 50"},
    "run_b": {"agent": "Claude Code headless (claude -p), version " + subprocess.check_output(["claude","--version"]).decode().strip(),
              "model": "claude-opus-5-5", "fresh_process_per_question": True, "parallelism": 5,
              "tools": "only the gita MCP server (get_verse, get_range, keyword_search, semantic_search, hybrid_search); built-in tools disabled (--tools \"\"), --strict-mcp-config, --setting-sources \"\" , empty cwd",
              "prompt_template": instr + "{question}",
              "extraction": {"retrieved_ids": "verse ids in all tool results, first-seen order",
                             "cited_ids": "chapter.verse ids appearing in the final answer text that exist in the corpus",
                             "quoted_text": "blockquote lines and double-quoted spans >=20 chars from the answer; exact_substring_of lists retrieved verses (and field: translation/transliteration/sanskrit) whose stored text contains the quote (whitespace/case-normalised). Informational only, not a score."}}},
  "questions": per_q}
json.dump(out, open("eval/results/run-2026-11-01.json","w"), indent=2, ensure_ascii=False)
print(sum(p["run_b"]["tool_call_count"] for p in per_q), "calls;", sum(p["run_b"]["cost_usd"] or 0 for p in per_q), "usd")
for p in per_q[:3]+per_q[-2:]: print(p["id"], p["run_b"]["tool_call_count"], p["run_b"]["cited_ids"][:8], [[m["id"] for m in x["exact_substring_of"]] for x in p["run_b"]["quoted_text"]][:4])
