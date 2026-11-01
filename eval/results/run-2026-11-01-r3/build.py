"""Assemble eval/results/run-2026-11-01-r3.json from the Run A output and the Run B records/transcripts.

    PYTHONPATH=src python3 eval/results/run-2026-11-01-r3/build.py RUN_A_JSON RUNB_DIR

run_b.answer is the text the renderer rendered, before rendering: the agent's last raw output,
redacted exactly as agent.runner does when it still fails the validator. score.py reads it directly
(no separate score_input step). run_a.top10 is the rewrite_on list (the scored setting).
"""
import json, re, sqlite3, subprocess, sys
from pathlib import Path

from agent.prompt import FINAL_ANSWER_PROMPT, MAX_TOOL_ROUNDS, RETRY_TEMPLATE, SYSTEM_PROMPT
from validator import validate
from validator.checks import redact

RUN_A, RUNB = sys.argv[1], Path(sys.argv[2])
qs = json.load(open("eval/questions.json"))
run_a = {r["id"]: r for r in json.load(open(RUN_A))}
verses = {v["id"] for v in json.load(open("data/gita.json"))}
sh = lambda *a: subprocess.check_output(a).decode().strip()


def ids_in(obj, acc):
    if isinstance(obj, dict):
        if isinstance(obj.get("id"), str) and obj["id"] in verses and "chapter" in obj:
            acc.append(obj["id"])
        for v in obj.values():
            ids_in(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            ids_in(v, acc)


def uniq(xs):
    out = []
    for x in xs:
        if x not in out:
            out.append(x)
    return out


def transcript(paths):
    """Tool calls (with returned ids) from the stream-json files of one agent attempt."""
    calls, pending, retrieved = [], {}, []
    for path in paths:
        for line in open(path):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") == "assistant":
                for c in d["message"]["content"]:
                    if c.get("type") == "tool_use":
                        call = {"tool": c["name"].removeprefix("mcp__gita__"), "input": c["input"],
                                "is_error": False, "returned_ids": []}
                        pending[c["id"]] = call
                        calls.append(call)
            elif d.get("type") == "user" and isinstance(d["message"]["content"], list):
                for c in d["message"]["content"]:
                    if c.get("type") == "tool_result" and c["tool_use_id"] in pending:
                        call = pending[c["tool_use_id"]]
                        call["is_error"] = bool(c.get("is_error"))
                        content = c["content"]
                        texts = [content] if isinstance(content, str) else [x.get("text", "") for x in content if isinstance(x, dict)]
                        acc = []
                        for t in texts:
                            try:
                                ids_in(json.loads(t), acc)
                            except Exception:
                                if call["is_error"]:
                                    call["error"] = t[:500]
                        if call["tool"] != "report_data_issue":
                            call["returned_ids"] = uniq(acc)
                            retrieved += acc
    return {"tool_call_count": len(calls), "tool_calls": calls, "retrieved_ids": uniq(retrieved)}


per_q = []
for q in qs:
    rec = json.load(open(RUNB / f"{q['id']}.record.json"))
    a = run_a[q["id"]]
    tdir = RUNB / q["id"] / f"try{rec.get('infra_tries', 1)}"
    attempts = []
    for i, raw in enumerate(rec.get("attempts", [])):
        files = sorted(tdir.glob(f"call{i + 1}.*.jsonl"), key=lambda p: (p.name.endswith("final.jsonl"), p.name))
        t = transcript(files)
        st = (rec.get("attempt_stats") or [{}] * (i + 1))[i]
        attempts.append({"raw_output": raw, "validator_issues": rec["issues"][i],
                         "validator_ok": not any(x["severity"] == "error" for x in rec["issues"][i]),
                         "forced_final_answer": st.get("forced_final_answer"), "tool_rounds": st.get("tool_rounds"),
                         "seconds": st.get("seconds"), "tokens": st.get("tokens"), "cost_usd": st.get("cost_usd"),
                         "rewrite": st.get("rewrite"), **t})
    answer = None
    if rec.get("attempts"):
        answer = rec["attempts"][-1]
        check = validate(answer)
        if not check.ok:
            answer = redact(answer, check)
    per_q.append({"id": q["id"], "type": q["type"], "question": q["question"],
        "run_a": {"top10": a["rewrite_on"]["top10"], "rewrite_on": a["rewrite_on"], "rewrite_off": a["rewrite_off"]},
        "run_b": {"error": rec.get("error"), "attempt_count": len(attempts), "attempts": attempts,
                  "answer": answer,
                  "redacted": rec.get("redacted"), "render_events": rec.get("render_events"),
                  "placeholders_in_answer": uniq(re.findall(r"\{\{(?:verse|quote):[^}]*\}\}", answer or "")),
                  "cited_ids": rec.get("cited"),
                  "retrieved_ids": uniq([i for at in attempts for i in at["retrieved_ids"]]),
                  "tool_call_count": sum(at["tool_call_count"] for at in attempts),
                  "data_issue_reports": sum(1 for at in attempts for c in at["tool_calls"] if c["tool"] == "report_data_issue"),
                  "metrics": rec.get("metrics"),
                  "final_answer": rec.get("final"), "wall_s": rec.get("wall_s")}})

issues = [json.loads(l) for l in open(RUNB / "issues.jsonl")] if (RUNB / "issues.jsonl").exists() else []
meta = dict(sqlite3.connect("data/gita.sqlite").execute("select key, value from index_meta").fetchall())
out = {"run_date": "2026-11-01", "run_id": "run-2026-11-01-r3", "compare_to": "run-2026-11-01-r2",
  "commits": {"code_commit": sh("git", "rev-parse", "HEAD"),
              "branch": "claude/nice-ptolemy-78pg3l (on top of PR #9, claude/sleepy-fermat-6e5bad)",
              "base_pr9": sh("git", "rev-parse", "origin/claude/sleepy-fermat-6e5bad")},
  "code_note": ("Third run on 2026-11-01, after the cleanup on claude/nice-ptolemy-78pg3l: verse-text fixes (data/FIXES.md, "
                "second pass), report_data_issue tool and the stored-text rule, query rewriting on by default, 8-round tool cap "
                "with a forced final answer, coverage instructions in the agent prompt, per-answer metrics. Search index rebuilt "
                "from the corrected data. eval-key was not read during the run."),
  "settings": {
    "questions_file": "eval/questions.json", "question_count": len(qs),
    "index": {k: meta.get(k) for k in ("embedding_model", "embedding_dim", "fts_fingerprint", "embedding_fingerprint")},
    "run_a": {"tool": "hybrid_search", "args": {"limit": 10, "speaker": None, "chapter": None},
              "rewrite": True,
              "modes": {"rewrite_on": "rewrite left at its default (on) - scored", "rewrite_off": "rewrite=False - for comparison"},
              "invocation": "gita_search.core.GitaSearch().hybrid_search (the function the MCP tool wraps); routing and speaker/chapter detection on (defaults)",
              "top10_note": "reference-routed questions return every named verse; truncated to the first 10",
              "rewriter": "gita_search.rewrite.default_rewriter() = CLIRewriter (no ANTHROPIC_API_KEY in the container): same model, prompt, schema and effort as ClaudeRewriter, through the Claude Code CLI"},
    "run_b": {"pipeline": "agent.runner.answer(question, agent=ClaudeCLIAgent(...), retries=1): agent -> validator -> (one retry with feedback if errors) -> redact if still failing -> renderer",
              "agent": "Claude Code headless (claude -p), " + sh("claude", "--version"),
              "model": "claude-opus-5-5", "max_tool_rounds": MAX_TOOL_ROUNDS, "parallelism": 5,
              "query_rewriting_in_tools": "on (default)",
              "agent_command": "agent.claude_cli.ClaudeCLIAgent, unchanged (stream-json transcripts saved per call)",
              "system_prompt": SYSTEM_PROMPT, "retry_template": RETRY_TEMPLATE, "final_answer_prompt": FINAL_ANSWER_PROMPT,
              "data_issue_reports_file": "run-2026-11-01-r3/issues.jsonl (GITA_ISSUES_PATH)",
              "fields": {"answer": "text the renderer rendered, before rendering (placeholders); what score.py checks",
                         "attempts[].raw_output": "agent output with placeholders, before validation/rendering",
                         "attempts[].validator_issues": "Validator issues for that attempt (severity error/warning)",
                         "metrics": "runner metrics for the answer: tool calls/rounds, time, tokens, estimated cost (incl. query rewriting)",
                         "final_answer": "rendered answer (placeholders replaced with stored text)",
                         "cited_ids": "verse ids the renderer rendered", "retrieved_ids": "verse ids in any search/get tool result, all attempts"}}},
  "data_issue_reports": issues,
  "questions": per_q}
json.dump(out, open("eval/results/run-2026-11-01-r3.json", "w"), indent=2, ensure_ascii=False)
print("errors:", [p["id"] for p in per_q if p["run_b"]["error"]])
print("retried:", [p["id"] for p in per_q if p["run_b"]["attempt_count"] > 1], "redacted:", [p["id"] for p in per_q if p["run_b"]["redacted"]])
print("forced:", [p["id"] for p in per_q if (p["run_b"]["metrics"] or {}).get("forced_final_answer")])
print("cost:", round(sum((p["run_b"]["metrics"] or {}).get("cost_usd") or 0 for p in per_q), 2), "issues reported:", len(issues))
