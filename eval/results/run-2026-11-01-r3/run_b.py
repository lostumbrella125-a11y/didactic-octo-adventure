"""Run B: the full chatbot pipeline (agent -> validator -> renderer) on every question.

agent.runner.answer(question, agent=ClaudeCLIAgent(...), retries=1), unchanged: the agent has at most
8 tool rounds per attempt (forced final answer at the limit), query rewriting is on by default in the
search tools, and every answer's metrics (tool calls, time, tokens, cost) come from the runner.
Each question's stream-json transcripts go to OUTDIR/<id>/, data-issue reports to OUTDIR/issues.jsonl.

    PYTHONPATH=src python3 eval/results/run-2026-11-01-r3/run_b.py OUTDIR [ids...]
"""
import json, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent.claude_cli import ClaudeCLIAgent, AgentError
from agent.runner import answer

OUT = Path(sys.argv[1]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
qs = json.load(open("eval/questions.json"))
if len(sys.argv) > 2:
    qs = [q for q in qs if q["id"] in sys.argv[2:]]
ENV = {"GITA_ISSUES_PATH": str(OUT / "issues.jsonl")}

lock = threading.Lock()


def one(q):
    out = OUT / f"{q['id']}.record.json"
    if out.exists():
        return
    rec = None
    for infra_try in range(3):  # infrastructure retries only (CLI crash / no result)
        t = time.time()
        agent = ClaudeCLIAgent(transcript_dir=OUT / q["id"] / f"try{infra_try + 1}", env=ENV)
        try:
            r = answer(q["question"], agent=agent, retries=1)
            rec = {"id": q["id"], **r.log_record(), "error": None, "infra_tries": infra_try + 1}
            break
        except AgentError as e:
            rec = {"id": q["id"], "question": q["question"], "error": f"AgentError: {e}",
                   "infra_tries": infra_try + 1}
            time.sleep(10)
    rec["wall_s"] = round(time.time() - t, 1)
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    with lock:
        m = rec.get("metrics") or {}
        print(q["id"], "ERROR " + rec["error"][:200] if rec["error"] else
              f"attempts={m.get('attempts')} tools={m.get('tool_calls')}/{m.get('tool_rounds')}r "
              f"forced={m.get('forced_final_answer')} {m.get('seconds')}s ${m.get('cost_usd')}", flush=True)


with ThreadPoolExecutor(5) as ex:
    list(ex.map(one, qs))
