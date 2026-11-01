"""Assemble eval/results/run-2026-11-01-r2.json from the Run A output and Run B records/transcripts.

    python3 eval/results/run-2026-11-01-r2/build.py RUN_A_JSON RUNB_DIR
"""
import glob, json, re, subprocess, sys
RUN_A, RUNB = sys.argv[1], sys.argv[2]
qs = json.load(open("eval/questions.json"))
run_a = {r["id"]: r for r in json.load(open(RUN_A))}
verses = {v["id"] for v in json.load(open("data/gita.json"))}
sh = lambda *a: subprocess.check_output(a).decode().strip()

def ids_in(obj, acc):
    if isinstance(obj, dict):
        if isinstance(obj.get("id"), str) and obj["id"] in verses and "chapter" in obj: acc.append(obj["id"])
        for v in obj.values(): ids_in(v, acc)
    elif isinstance(obj, list):
        for v in obj: ids_in(v, acc)
def uniq(xs):
    out = []; [out.append(x) for x in xs if x not in out]; return out

def transcript(path):
    calls, pending, retrieved, meta = [], {}, [], {}
    for line in open(path):
        try: d = json.loads(line)
        except ValueError: continue
        if d.get("type") == "assistant":
            for c in d["message"]["content"]:
                if c.get("type") == "tool_use":
                    call = {"tool": c["name"].removeprefix("mcp__gita__"), "input": c["input"], "is_error": False, "returned_ids": []}
                    pending[c["id"]] = call; calls.append(call)
        elif d.get("type") == "user" and isinstance(d["message"]["content"], list):
            for c in d["message"]["content"]:
                if c.get("type") == "tool_result" and c["tool_use_id"] in pending:
                    call = pending[c["tool_use_id"]]; call["is_error"] = bool(c.get("is_error"))
                    content = c["content"]
                    texts = [content] if isinstance(content, str) else [x.get("text", "") for x in content if isinstance(x, dict)]
                    acc = []
                    for t in texts:
                        try: ids_in(json.loads(t), acc)
                        except Exception:
                            if call["is_error"]: call["error"] = t[:500]
                    call["returned_ids"] = uniq(acc); retrieved += acc
        elif d.get("type") == "result":
            meta = {"num_turns": d.get("num_turns"), "duration_ms": d.get("duration_ms"), "cost_usd": d.get("total_cost_usd")}
    return {"tool_call_count": len(calls), "tool_calls": calls, "retrieved_ids": uniq(retrieved), **meta}

per_q = []
for q in qs:
    rec = json.load(open(f"{RUNB}/{q['id']}.record.json"))
    a = run_a[q["id"]]
    attempts = []
    for i, raw in enumerate(rec.get("attempts", [])):
        t = transcript(f"{RUNB}/{q['id']}.attempt{i+1}.jsonl")
        attempts.append({"raw_output": raw, "validator_issues": rec["issues"][i],
                         "validator_ok": not any(x["severity"] == "error" for x in rec["issues"][i]),
                         **t})
    placeholders = uniq(re.findall(r"\{\{(?:verse|quote):[^}]*\}\}", rec["attempts"][-1])) if rec.get("attempts") else []
    per_q.append({"id": q["id"], "type": q["type"], "question": q["question"],
        "run_a": {"rewrite_off": a["rewrite_off"], "rewrite_on": a["rewrite_on"]},
        "run_b": {"error": rec.get("error"), "attempt_count": len(attempts), "attempts": attempts,
                  "redacted": rec.get("redacted"), "render_events": rec.get("render_events"),
                  "placeholders_in_final_raw": placeholders,
                  "cited_ids": rec.get("cited"),
                  "retrieved_ids": uniq([i for at in attempts for i in at["retrieved_ids"]]),
                  "tool_call_count": sum(at["tool_call_count"] for at in attempts),
                  "cost_usd": round(sum(at.get("cost_usd") or 0 for at in attempts), 4),
                  "final_answer": rec.get("final"), "wall_s": rec.get("wall_s")}})

branches = {
  "pr1_gita_db (claude/adoring-allen-tc869z)": "origin/claude/adoring-allen-tc869z",
  "pr8_verse_text_fixes (claude/elegant-gauss-t58a4i)": "origin/claude/elegant-gauss-t58a4i",
  "pr3_search (claude/exciting-mendel-bb4j7t)": "origin/claude/exciting-mendel-bb4j7t",
  "pr6_query_routing_rewrite (claude/sweet-fermi-jxg8j9)": "origin/claude/sweet-fermi-jxg8j9",
  "pr7_placeholders_validator_renderer (claude/elegant-babbage-tr9a84)": "origin/claude/elegant-babbage-tr9a84",
  "pr2_questions (claude/trusting-wozniak-x31gst)": "origin/claude/trusting-wozniak-x31gst",
  "default_branch (claude/nice-gauss-v4ihwi)": "origin/claude/nice-gauss-v4ihwi"}
commits = {"code_commit (merge of all PRs below, the code the run used)": sh("git", "rev-parse", "HEAD"),
           **{k: sh("git", "rev-parse", v) for k, v in branches.items()}}
import sqlite3
meta = dict(sqlite3.connect("data/gita.sqlite").execute("select key, value from index_meta").fetchall())
from agent.prompt import SYSTEM_PROMPT, RETRY_TEMPLATE
out = {"run_date": "2026-11-01", "run_id": "run-2026-11-01-r2",
  "compare_to": "run-2026-11-01",
  "commits": commits,
  "code_note": ("Second run on 2026-11-01. No PR is merged into the default branch yet, so this run used a local merge "
                "of PRs #1+#8 (corrected data), #3 (search), #6 (routing/filters/rewriting), #7 (placeholder agent, "
                "validator, renderer) and #2 (questions). Search index rebuilt from the corrected data/gita.sqlite. "
                "eval-key was not fetched or read during the run. Not scored."),
  "settings": {
    "questions_file": "eval/questions.json", "question_count": len(qs),
    "index": {k: meta.get(k) for k in ("embedding_model", "embedding_dim", "fts_fingerprint", "embedding_fingerprint")},
    "run_a": {"tool": "hybrid_search", "args": {"limit": 10, "speaker": None, "chapter": None},
              "modes": {"rewrite_off": "rewrite=False", "rewrite_on": "rewrite=True"},
              "invocation": "gita_search.core.GitaSearch().hybrid_search (the function the MCP tool wraps); routing and speaker/chapter detection on (defaults)",
              "top10_note": "reference-routed questions return every named verse; truncated to the first 10",
              "rewriter": ("cli_rewriter.CLIRewriter: same model (claude-opus-5-5), SYSTEM_PROMPT, JSON schema, low effort "
                           "and clean_rewrites as gita_search.rewrite.ClaudeRewriter, but called through the Claude Code CLI "
                           "because the container had no ANTHROPIC_API_KEY. One rewrite per question, shared by plan and search.")},
    "run_b": {"pipeline": "agent.runner.answer(question, retries=1): agent -> validator -> (one retry with feedback if errors) -> redact if still failing -> renderer",
              "agent": "Claude Code headless (claude -p), " + sh("claude", "--version"),
              "model": "claude-opus-5-5", "fresh_process_per_agent_attempt": True, "parallelism": 5,
              "agent_command": "agent.claude_cli.ClaudeCLIAgent's command with --output-format stream-json --verbose (to record tool calls)",
              "system_prompt": SYSTEM_PROMPT, "retry_template": RETRY_TEMPLATE,
              "fields": {"attempts[].raw_output": "agent output with placeholders, before validation/rendering",
                         "attempts[].validator_issues": "Validator issues for that attempt (severity error/warning)",
                         "final_answer": "rendered answer (placeholders replaced with stored text)",
                         "cited_ids": "verse ids the renderer rendered", "retrieved_ids": "verse ids in any tool result, all attempts"}}},
  "questions": per_q}
json.dump(out, open("eval/results/run-2026-11-01-r2.json", "w"), indent=2, ensure_ascii=False)
print("errors:", [p["id"] for p in per_q if p["run_b"]["error"]])
print("retried:", [p["id"] for p in per_q if p["run_b"]["attempt_count"] > 1], "redacted:", [p["id"] for p in per_q if p["run_b"]["redacted"]])
print("cost:", round(sum(p["run_b"]["cost_usd"] for p in per_q), 2))
