"""Run B: the full chatbot pipeline (agent -> validator -> renderer) on every question.

Uses agent.runner.answer() unchanged (retries=1). The agent is agent.claude_cli.ClaudeCLIAgent's exact
command (same model, system prompt, tools, flags), except --output-format stream-json so the tool
calls can be recorded. Every agent attempt is a fresh `claude -p` process.

    PYTHONPATH=src python3 eval/results/run-2026-11-01-r2/run_b.py OUTDIR [ids...]
"""
import json, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent.claude_cli import GITA_MCP_SCRIPT, DEFAULT_MODEL, AgentError
from agent.prompt import SYSTEM_PROMPT
from agent.runner import answer

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
qs = json.load(open("eval/questions.json"))
if len(sys.argv) > 2:
    qs = [q for q in qs if q["id"] in sys.argv[2:]]


class StreamAgent:
    def __init__(self, qid):
        self.qid, self.n = qid, 0

    def __call__(self, prompt):
        self.n += 1
        cfg = {"mcpServers": {"gita": {"command": "bash", "args": [str(GITA_MCP_SCRIPT)]}}}
        for attempt in range(3):  # infrastructure retries only (no result / API error)
            with tempfile.TemporaryDirectory(prefix="gita-agent-") as tmp:
                (Path(tmp) / "mcp.json").write_text(json.dumps(cfg))
                cmd = ["claude", "-p", prompt, "--model", DEFAULT_MODEL, "--system-prompt", SYSTEM_PROMPT,
                       "--tools", "", "--mcp-config", str(Path(tmp) / "mcp.json"), "--strict-mcp-config",
                       "--allowedTools", "mcp__gita__*", "--setting-sources", "",
                       "--output-format", "stream-json", "--verbose", "--no-session-persistence"]
                p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=900)
            path = OUT / f"{self.qid}.attempt{self.n}.jsonl"
            path.write_text(p.stdout)
            res = None
            for line in p.stdout.splitlines():
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("type") == "result":
                    res = d
            if res and res.get("subtype") == "success" and not res.get("is_error"):
                return res["result"]
            time.sleep(5)
        raise AgentError(f"{self.qid} attempt {self.n}: agent failed: {p.stderr[-500:]}")


lock = threading.Lock()
def one(q):
    out = OUT / f"{q['id']}.record.json"
    if out.exists():
        return q["id"], "cached"
    t = time.time()
    try:
        r = answer(q["question"], agent=StreamAgent(q["id"]), retries=1)
        rec = {"id": q["id"], **r.log_record(), "error": None}
    except Exception as e:
        rec = {"id": q["id"], "question": q["question"], "error": f"{type(e).__name__}: {e}"}
    rec["wall_s"] = round(time.time() - t, 1)
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    with lock:
        print(q["id"], "error" if rec["error"] else f"attempts={len(rec['attempts'])} redacted={rec['redacted']}", flush=True)
    return q["id"], rec["error"]

with ThreadPoolExecutor(5) as ex:
    list(ex.map(one, qs))
