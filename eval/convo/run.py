#!/usr/bin/env python3
"""Run the conversation benchmark: simulated users talk to the real server, then each conversation
is judged and the run is scored.

    git fetch origin eval-key
    python3 eval/convo/run.py                         # dev split, 2 reps per scenario
    python3 eval/convo/run.py --ids vague-01,clear-01 --reps 1 --run-id smoke
    python3 eval/convo/run.py --split heldout --final-check   # final checks only, see README

What one run does:
1. Starts the server (eval/convo/serve.sh: the production app on the Claude Code CLI backend, fresh
   users DB, every `claude` call logged) unless --base-url points at a running one.
2. For each scenario x rep: signs up a fresh user, sets the profile (language, age range, life
   stage), and lets the simulated user (simuser.py) talk to POST /v1/ask, passing conversation_id
   back each turn, so the server's own 10-turn memory is used. The two reps of a scenario run one
   after the other (never at the same time), so `claude` calls can be matched to turns.
3. Joins each turn with the server's answer log (tokens, tool calls, rounds, attempts), the stored
   placeholder answer, and the per-call token log (est. cost by model).
4. Judges each conversation (judge.py, a separate model call) and writes
   eval/convo/runs/<run_id>/run.json, then scores it (scorecard.py -> scores.json, report.md).
Held-out conversations are written to var/convo-heldout/<run_id>/ (gitignored), never to runs/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import (  # noqa: E402
    HELDOUT_DIR,
    ROOT,
    RUNS,
    add_usage,
    load_key,
    load_scenarios,
    reply_as_seen,
    summarise_models,
    tokens_from_model_usage,
)
from judge import judge  # noqa: E402
from simuser import SimUser  # noqa: E402

sys.path.insert(0, str(ROOT / "eval"))
from api_run import Api, ApiError, _maybe_json, normalise_log, placeholder_answer  # noqa: E402
from api_run import load_verses as load_verse_db  # noqa: E402

sys.path.insert(0, str(ROOT / "docs" / "schemas"))
from check_examples import check_stream, parse_sse  # noqa: E402

API_LANGUAGE = {"hi-Latn": "hi"}
DEFAULT_SIM_MODEL = "claude-sonnet-5-5"
DEFAULT_JUDGE_MODEL = "claude-opus-5-5"


# ------------------------------------------------------------------ HTTP
def ask(api: Api, token: str, question: str, conversation_id: str | None, language: str) -> dict:
    """POST /v1/ask with conversation_id; returns status, events [(event, data, t)], error body."""
    conn = api._conn()
    body = json.dumps({"question": question, "conversation_id": conversation_id}).encode()
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream", "Accept-Language": language,
               "Authorization": f"Bearer {token}"}
    t0 = time.monotonic()
    try:
        conn.request("POST", api.prefix + "/v1/ask", body=body, headers=headers)
        resp = conn.getresponse()
        if resp.status != 200:
            raw = resp.read()
            try:
                err = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                err = {"raw": raw.decode("utf-8", "replace")[:500]}
            return {"status": resp.status, "events": [], "error_body": err}
        events, frame = [], []
        while True:
            line = resp.readline()
            if not line:
                break
            s = line.decode("utf-8").rstrip("\r\n")
            if s == "":
                if frame:
                    for ev, data in parse_sse("\n".join(frame)):
                        events.append((ev, data, round(time.monotonic() - t0, 3)))
                    frame = []
                    if events and events[-1][0] in ("done", "error"):
                        break
                continue
            frame.append(s)
        return {"status": 200, "events": events, "error_body": None}
    finally:
        conn.close()


def new_user(api: Api, scenario: dict, tag: str) -> dict:
    lang = API_LANGUAGE.get(scenario["language"], scenario["language"])
    email = f"convo-{tag}-{secrets.token_hex(4)}@example.com"
    auth = api.request("POST", "/v1/auth/signup", {"email": email, "password": secrets.token_urlsafe(18),
                                                   "language": lang})
    prof = {"language": lang, **(scenario.get("profile") or {})}
    api.request("PUT", "/v1/profile", prof, token=auth["token"])
    return {"token": auth["token"], "user_id": auth["user"]["id"], "email": email, "language": lang, "profile": prof}


# ------------------------------------------------------------------ one conversation
def run_conversation(api: Api, scenario: dict, key: dict, rep: int, sim_model: str, sim_effort: str | None,
                     log) -> dict:
    sid = scenario["id"]
    user = new_user(api, scenario, f"{sid}-r{rep}")
    sim = SimUser(scenario, key, sim_model, sim_effort)
    turns: list[dict] = []
    cid = None
    sim_usage = None
    stop_reason = "max_turns"
    consecutive_errors = 0
    t_conv = time.time()
    for n in range(1, scenario["max_turns"] + 1):
        try:
            decision, u = sim.next(turns, n)
        except Exception as e:  # noqa: BLE001
            stop_reason = f"simuser_error: {e}"
            break
        sim_usage = add_usage(sim_usage, u)
        if decision["end"]:
            stop_reason = "simuser_ended_early" if decision.get("early") else "simuser_ended"
            break
        msg = decision["message"]
        t_start = time.time()
        try:
            r = ask(api, user["token"], msg, cid, user["language"])
        except (OSError, http.client.HTTPException) as e:
            r = {"status": None, "events": [], "error_body": {"error": {"code": "client_error", "message": str(e)}}}
        t_end = time.time()
        turn = {"turn": n, "user": msg, "sim": {"goal_progress": decision.get("goal_progress"), "usage": u},
                "t_start": t_start, "t_end": t_end, "http_status": r["status"]}
        ev = r["events"]
        if r["status"] != 200:
            eb = r["error_body"] or {}
            turn["error"] = {"code": (eb.get("error") or {}).get("code") or f"http_{r['status']}",
                             "message": (eb.get("error") or {}).get("message")}
        else:
            plain = [(e, d) for e, d, _ in ev]
            try:
                check_stream(plain)
                turn["stream_valid"] = True
            except (AssertionError, ValueError, KeyError) as e:
                turn["stream_valid"], turn["stream_error"] = False, f"{type(e).__name__}: {e}"
            meta = next((d for e, d, _ in ev if e == "meta"), {})
            cid = meta.get("conversation_id") or cid
            turn["conversation_id"], turn["message_id"] = meta.get("conversation_id"), meta.get("message_id")
            last = ev[-1] if ev else None
            if last and last[0] == "done":
                ans = last[1].get("answer") or {}
                turn["error"] = None
                turn["blocks"] = ans.get("blocks") or []
                turn["answer_language"] = ans.get("language")
                turn["cited_api"] = ans.get("cited") or []
                turn["message_id"] = last[1].get("message_id") or turn["message_id"]
            elif last and last[0] == "error":
                turn["error"] = {"code": last[1].get("code"), "message": last[1].get("message")}
            else:
                turn["error"] = {"code": "stream_incomplete", "message": "stream ended without done or error"}
            turn["timing"] = {"first_text_s": next((t for e, _, t in ev if e in ("text", "verse")), None),
                              "done_s": ev[-1][2] if ev else None}
        turn["reply_seen"] = reply_as_seen(turn.get("blocks"), turn.get("error"))
        turns.append(turn)
        consecutive_errors = consecutive_errors + 1 if turn.get("error") else 0
        log(f"  {sid} r{rep} t{n}: {(turn.get('error') or {}).get('code') or 'ok'} "
            f"{round(t_end - t_start, 1)}s")
        if consecutive_errors >= 2:
            stop_reason = "two_errors_in_a_row"
            break
    return {"scenario": sid, "rep": rep, "split": scenario["split"], "category": scenario["category"],
            "language": scenario["language"], "user": {k: v for k, v in user.items() if k != "token"},
            "conversation_id": cid, "stop_reason": stop_reason, "seconds": round(time.time() - t_conv, 1),
            "turns": turns, "sim_usage": sim_usage}


# ------------------------------------------------------------------ joins after the run
def read_db(users_db: str, message_ids: list[str]) -> tuple[dict, dict]:
    """({message_id: answer log}, {message_id: stored placeholder answer})."""
    if not users_db or not Path(users_db).exists():
        return {}, {}
    con = sqlite3.connect(f"file:{users_db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    logs, phs = {}, {}
    try:
        ids = [m for m in message_ids if m]
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            qm = ",".join("?" * len(chunk))
            for r in con.execute(f"SELECT * FROM answer_logs WHERE message_id IN ({qm})", chunk):
                row = {k: _maybe_json(r[k]) for k in r.keys()}  # noqa: SIM118 (sqlite3.Row)
                logs[row["message_id"]] = normalise_log(row)
            for r in con.execute(f"SELECT id, answer_placeholder FROM messages WHERE id IN ({qm})", chunk):
                phs[r["id"]] = r["answer_placeholder"]
    finally:
        con.close()
    return logs, phs


def load_calls(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def attach_calls(convs: list[dict], calls: list[dict]) -> dict:
    """Match each logged `claude` call to its turn: agent/direct calls by time window + the turn's
    message in the prompt; the final-answer call and query rewrites by the agent's usage-log path."""
    turns = [t for c in convs for t in c["turns"]]
    for t in turns:
        t["calls"] = []
    by_log: dict[str, dict] = {}
    unmatched = []
    for c in calls:
        if c.get("kind") not in ("agent", "direct"):
            continue
        prompt = c.get("prompt") or ""
        ts = c.get("t") or 0
        cands = [t for t in turns if t["t_start"] - 2 <= ts <= t["t_end"] + 2 and t["user"].strip() in prompt]
        if len(cands) > 1:  # several turns quote the same text (e.g. history): the newest message wins
            cands = [t for t in cands if prompt.rstrip().endswith(t["user"].strip())] or cands
        if len(cands) != 1:
            unmatched.append({"kind": c.get("kind"), "t": ts, "candidates": len(cands)})
            continue
        cands[0]["calls"].append(c)
        if c.get("usage_log"):
            by_log[c["usage_log"]] = cands[0]
    for c in calls:
        if c.get("kind") in ("agent_final", "rewrite"):
            t = by_log.get(c.get("usage_log"))
            if t is None:
                unmatched.append({"kind": c.get("kind"), "t": c.get("t"), "candidates": 0})
                continue
            t["calls"].append(c)
    for t in turns:
        models: dict[str, dict] = {}
        kinds: dict[str, int] = {}
        cli = 0.0
        for c in t["calls"]:
            kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
            res = c.get("result") or {}
            cli += float(res.get("total_cost_usd") or 0)
            for m, mu in (res.get("modelUsage") or {}).items():
                tk = tokens_from_model_usage(mu)
                cur = models.setdefault(m, dict.fromkeys(tk, 0))
                for k, v in tk.items():
                    cur[k] += v
        t["call_usage"] = summarise_models(models, cli) if t["calls"] else None
        t["call_kinds"] = kinds
        t["calls"] = [{"kind": c["kind"], "model": c.get("model"), "seconds": c.get("seconds")} for c in t["calls"]]
    return {"calls_logged": len(calls), "unmatched": len(unmatched), "unmatched_detail": unmatched[:20]}


def finish_turns(convs: list[dict], logs: dict, phs: dict, verses: dict) -> None:
    for c in convs:
        for t in c["turns"]:
            mid = t.get("message_id")
            lg = logs.get(mid) if mid else None
            t["answer_log"] = lg
            t["answer_placeholder_raw"] = phs.get(mid) if mid else None
            t["answer_from_blocks"] = placeholder_answer(t.get("blocks") or [], verses) if not t.get("error") else ""
            cu = t.get("call_usage")
            tc = (lg or {}).get("tool_calls")
            t["efficiency"] = {
                "tokens": (cu or {}).get("tokens") or (lg or {}).get("tokens"),
                "total_tokens": (cu or {}).get("total_tokens") if cu else (lg or {}).get("total_tokens"),
                "tool_calls": len(tc) if isinstance(tc, list) else None,
                "tool_rounds": (lg or {}).get("tool_rounds"),
                "model_calls": sum((t.get("call_kinds") or {}).values()) if cu else None,
                "rewrite_calls": (t.get("call_kinds") or {}).get("rewrite", 0) if cu else None,
                "attempts": (lg or {}).get("attempts"),
                "direct_lookup": (lg or {}).get("direct_lookup"),
                "redacted": (lg or {}).get("redacted"),
                "est_cost_usd": (cu or {}).get("est_usd"),
                "est_cost_5m_usd": (cu or {}).get("est_5m_usd"),
                "cli_cost_usd": (lg or {}).get("cost_usd"),
                "server_seconds": (lg or {}).get("seconds"),
                "cost_source": "call_log" if cu else ("answer_log" if lg else None),
            }


# ------------------------------------------------------------------ server
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(state: Path, log) -> tuple[subprocess.Popen, str]:
    port = free_port()
    state.mkdir(parents=True, exist_ok=True)
    out = open(state / "server.log", "w")
    p = subprocess.Popen(["bash", str(HERE / "serve.sh"), str(port), str(state)], stdout=out, stderr=subprocess.STDOUT,
                         env=dict(os.environ), cwd=ROOT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(120):
        if p.poll() is not None:
            raise SystemExit(f"server exited early; see {state / 'server.log'}")
        try:
            with urllib.request.urlopen(base + "/health", timeout=2) as r:
                if r.status == 200:
                    log(f"server up at {base} (state {state})")
                    return p, base
        except OSError:
            time.sleep(1)
    p.kill()
    raise SystemExit("server did not become healthy in 120s")


def server_settings() -> dict:
    keys = ("GITA_AGENT_MODEL", "GITA_REWRITE_MODEL", "GITA_DIRECT_MODEL", "GITA_REWRITE", "HISTORY_TURNS",
            "PIPELINE_TIMEOUT_S", "GITA_AGENT_EFFORT", "CLAUDE_EFFORT")
    env = {k: os.environ[k] for k in keys if os.environ.get(k)}
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "src", "server"], cwd=ROOT, capture_output=True,
                                    text=True).stdout.strip())
    except OSError:
        commit, dirty = None, None
    return {"env": env, "commit": commit, "product_code_dirty": dirty, "backend": "cli"}


def rejoin(run_id: str, key_path: str | None, no_report_update: bool) -> None:
    from scorecard import load_run, save_run
    from scorecard import main as score_main
    meta, convs = load_run(run_id)
    state = ROOT / "var" / "convo" / run_id
    verses = load_verse_db(ROOT / "data" / "gita.sqlite")
    logs, phs = read_db(str(state / "users.sqlite"), [t.get("message_id") for c in convs for t in c["turns"]])
    meta["call_log"] = attach_calls(convs, load_calls(state / "calls.jsonl"))
    meta["answer_logs_found"] = len(logs)
    finish_turns(convs, logs, phs, verses)
    save_run(run_id, meta, convs)
    (RUNS / run_id / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    score_main(["--run-id", run_id] + (["--no-report-update"] if no_report_update else [])
               + (["--key", key_path] if key_path else []))


# ------------------------------------------------------------------ main
def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    ap.add_argument("--final-check", action="store_true",
                    help="required for --split heldout/all: held-out is for final checks, never for tuning")
    ap.add_argument("--ids", help="comma-separated scenario ids (within the split)")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--workers", type=int, default=6, help="conversations in parallel")
    ap.add_argument("--run-id")
    ap.add_argument("--base-url", help="use a running server instead of starting one")
    ap.add_argument("--users-db", help="with --base-url: the server's users DB (answer logs, placeholders)")
    ap.add_argument("--call-log", help="with --base-url: the server's GITA_CALL_LOG (per-call tokens)")
    ap.add_argument("--key", help="hidden key file (default: git show origin/eval-key:eval/convo/key.json)")
    ap.add_argument("--sim-model", default=os.environ.get("CONVO_SIM_MODEL", DEFAULT_SIM_MODEL))
    ap.add_argument("--sim-effort", default="low")
    ap.add_argument("--judge-model", default=os.environ.get("CONVO_JUDGE_MODEL", DEFAULT_JUDGE_MODEL))
    ap.add_argument("--judge-effort", default=None)
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--no-report-update", action="store_true",
                    help="don't overwrite eval/convo/report.md (the run's own report.md is always written)")
    ap.add_argument("--rejoin", metavar="RUN_ID",
                    help="no new conversations: re-read the saved run's users DB and call log (var/convo/RUN_ID), "
                         "redo the per-turn joins, save and re-score")
    a = ap.parse_args(argv)
    if a.rejoin:
        return rejoin(a.rejoin, a.key, a.no_report_update)
    if a.split != "dev" and not a.final_check:
        ap.error("held-out scenarios are for final checks only: pass --final-check (and don't tune prompts on them)")

    scenarios = [s for s in load_scenarios() if a.split == "all" or s["split"] == a.split]
    if a.ids:
        want = set(a.ids.split(","))
        scenarios = [s for s in scenarios if s["id"] in want]
        missing = want - {s["id"] for s in scenarios}
        if missing:
            ap.error(f"unknown or out-of-split ids: {sorted(missing)}")
    key = load_key(a.key)
    run_id = a.run_id or f"convo-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d-%H%M')}-{a.split}"
    state = ROOT / "var" / "convo" / run_id
    lock = threading.Lock()

    def log(msg: str) -> None:
        with lock:
            print(msg, flush=True)

    server = None
    if a.base_url:
        base, users_db, call_log = a.base_url, a.users_db, Path(a.call_log) if a.call_log else None
    else:
        server, base = start_server(state, log)
        users_db, call_log = str(state / "users.sqlite"), state / "calls.jsonl"
    api = Api(base, timeout=900)
    started = dt.datetime.now(dt.timezone.utc)
    convs: list[dict] = []

    def scenario_task(s: dict) -> list[dict]:
        out = []
        for rep in range(1, a.reps + 1):  # reps of one scenario never overlap (call matching relies on it)
            log(f"start {s['id']} rep {rep}")
            try:
                c = run_conversation(api, s, key[s["id"]], rep, a.sim_model, a.sim_effort, log)
            except (ApiError, OSError) as e:
                c = {"scenario": s["id"], "rep": rep, "split": s["split"], "category": s["category"],
                     "language": s["language"], "turns": [], "stop_reason": f"setup_error: {e}", "sim_usage": None}
            if not a.no_judge and c["turns"]:
                try:
                    c["judge"], c["judge_usage"] = judge(s, key[s["id"]], c["turns"], a.judge_model, a.judge_effort)
                except Exception as e:  # noqa: BLE001
                    c["judge"], c["judge_error"] = None, f"{type(e).__name__}: {e}"
                    log(traceback.format_exc())
            log(f"done {s['id']} rep {rep}: {len(c['turns'])} turns, {c['stop_reason']}")
            out.append(c)
        return out

    order = sorted(scenarios, key=lambda s: -s["max_turns"])  # long chats first
    try:
        with ThreadPoolExecutor(max(1, a.workers)) as ex:
            for res in ex.map(scenario_task, order):
                convs.extend(res)
    finally:
        if server is not None:
            time.sleep(2)  # let the last answer logs commit
    verses = load_verse_db(ROOT / "data" / "gita.sqlite")
    logs, phs = read_db(users_db, [t.get("message_id") for c in convs for t in c["turns"]])
    call_stats = attach_calls(convs, load_calls(call_log)) if call_log else {"calls_logged": 0, "note": "no call log"}
    finish_turns(convs, logs, phs, verses)
    if server is not None:
        server.terminate()
        try:
            server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()

    order_ids = [s["id"] for s in load_scenarios()]
    convs.sort(key=lambda c: (order_ids.index(c["scenario"]), c["rep"]))
    meta = {"run_id": run_id, "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "finished_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "split": a.split, "final_check": a.final_check, "reps": a.reps, "workers": a.workers,
            "scenario_ids": [s["id"] for s in scenarios], "sim_model": a.sim_model, "sim_effort": a.sim_effort,
            "judge_model": None if a.no_judge else a.judge_model, "judge_effort": a.judge_effort,
            "server": server_settings(), "base_url": base if a.base_url else "started by run.py",
            "call_log": call_stats, "answer_logs_found": len(logs)}
    run_dir = RUNS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    dev = [c for c in convs if c["split"] == "dev"]
    held = [c for c in convs if c["split"] == "heldout"]
    if dev:
        (run_dir / "run.json").write_text(json.dumps({**meta, "conversations": dev}, indent=1, ensure_ascii=False) + "\n")
    if held:
        hd = HELDOUT_DIR / run_id
        hd.mkdir(parents=True, exist_ok=True)
        (hd / "run.json").write_text(json.dumps({**meta, "conversations": held}, indent=1, ensure_ascii=False) + "\n")
        log(f"held-out transcripts: {hd / 'run.json'} (gitignored)")
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    log(f"run saved: {run_dir}")
    from scorecard import main as score_main
    score_main(["--run-id", run_id] + (["--no-report-update"] if a.no_report_update else [])
               + (["--key", a.key] if a.key else []))


if __name__ == "__main__":
    main()
