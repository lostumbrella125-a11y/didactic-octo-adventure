"""CLI backend with a fake `claude` executable (no network): same prompts, lean MCP results,
flattened history, live statuses, direct lookup without tools; plus the MCP server's lean mode."""

from __future__ import annotations

import json
import stat
import sys
import textwrap

from pipeline_helpers import GOOD, ask, check_contract, done, good_answer

from pipeline.config import PipelineConfig
from pipeline.core import GitaPipeline, make_backend
from pipeline.interface import Profile, Status, Turn
from pipeline.prompts import CORE_PROMPT
from render import default_store


def fake_claude(tmp_path, answer=GOOD, direct_answer=None):
    log = tmp_path / "calls.jsonl"
    script = tmp_path / "claude"
    direct_answer = direct_answer or answer
    script.write_text(textwrap.dedent(f"""\
        #!{sys.executable}
        import json, os, sys
        a = sys.argv[1:]
        env = {{k: os.environ.get(k) for k in ("GITA_LEAN_RESULTS", "GITA_DB", "GITA_REWRITE_CONTEXT")}}
        open({str(log)!r}, "a").write(json.dumps({{"argv": a, "env": env}}) + "\\n")
        def emit(d): print(json.dumps(d), flush=True)
        usage = {{"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100,
                  "cache_creation_input_tokens": 7}}
        if "--mcp-config" not in a:  # direct lookup: plain JSON output, no tools
            emit({{"type": "result", "subtype": "success", "is_error": False, "result": {direct_answer!r},
                   "usage": usage, "total_cost_usd": 0.004}})
            sys.exit(0)
        emit({{"type": "assistant", "message": {{"id": "m1", "content": [
            {{"type": "tool_use", "name": "mcp__gita__hybrid_search", "input": {{"query": "work"}}}}]}}}})
        emit({{"type": "assistant", "message": {{"id": "m2", "content": [
            {{"type": "tool_use", "name": "mcp__gita__get_range", "input": {{"chapter": 2, "start": 46, "end": 48}}}}]}}}})
        emit({{"type": "assistant", "message": {{"id": "m3", "content": [{{"type": "text", "text": "x"}}]}}}})
        emit({{"type": "result", "subtype": "success", "is_error": False, "result": {answer!r},
               "usage": usage, "total_cost_usd": 0.02, "duration_api_ms": 100}})
        """))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script), log


def cli_pipeline(claude_bin, **kw):
    cfg = PipelineConfig(backend="cli", claude_bin=claude_bin, timeout_s=60, **kw)
    store = default_store()
    return GitaPipeline(cfg, make_backend(cfg, store), store)


def calls(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_cli_agent_uses_shared_prompts_lean_mcp_and_history(tmp_path):
    claude, log = fake_claude(tmp_path)
    pipe = cli_pipeline(claude)
    hist = [Turn("What does Krishna say about anger?", good_answer(verses=("2.63",)))]
    ev = ask(pipe, "Explain that verse more.", Profile(language="ta", occupation="nurse"), hist)
    check_contract(ev, "ta")
    d = done(ev)
    (c,) = calls(log)
    argv = c["argv"]
    system = argv[argv.index("--system-prompt") + 1]
    assert system.startswith(CORE_PROMPT) and "<user_profile>" in system and "nurse" in system
    prompt = argv[argv.index("-p") + 1]
    assert "<conversation_so_far>" in prompt and "{{verse:2.63}}" in prompt
    assert prompt.endswith("Current question:\nExplain that verse more.")
    assert c["env"]["GITA_LEAN_RESULTS"] == "1" and c["env"]["GITA_DB"].endswith("gita.sqlite")
    ctx = json.loads(c["env"]["GITA_REWRITE_CONTEXT"])
    assert ctx[0] == "User: What does Krishna say about anger?" and ctx[-1] == "User: Explain that verse more."
    st = [(e.stage, e.detail) for e in ev if isinstance(e, Status)]
    assert st == [("understanding", None), ("searching", None), ("reading", "2.46-2.48"), ("writing", None),
                  ("checking", None)]
    m = d.metrics
    assert m["backend"] == "cli" and m["tool_calls"] == ["hybrid_search", "get_range"] and m["tool_rounds"] == 2
    assert m["tokens"] == {"input": 10, "output": 5, "cache_read": 100, "cache_creation": 7}
    assert m["cost_usd"] == 0.02 and not m["direct_lookup"]


def test_cli_direct_lookup_has_no_tools(tmp_path):
    claude, log = fake_claude(tmp_path)
    d = done(ask(cli_pipeline(claude), "BG 2.47"))
    (c,) = calls(log)
    argv = c["argv"]
    assert argv[argv.index("--tools") + 1] == "" and "--mcp-config" not in argv
    assert d.metrics["direct_lookup"] and d.cited == ["2.47"] and d.metrics["cost_usd"] == 0.004


def test_cli_direct_model_only_for_direct_lookup(tmp_path):
    claude, log = fake_claude(tmp_path)
    pipe = cli_pipeline(claude, direct_model="claude-haiku-5-5")
    d = done(ask(pipe, "BG 2.47"))
    ask(pipe, "What does Krishna say about anger?")
    direct, agent = calls(log)
    assert direct["argv"][direct["argv"].index("--model") + 1] == "claude-haiku-5-5"
    assert agent["argv"][agent["argv"].index("--model") + 1] == "claude-opus-5-5"
    assert d.metrics["model"] == "claude-haiku-5-5"


def test_cli_retry_after_validator_rejection(tmp_path):
    bad = good_answer(interp="karmany evadhikaras te ma phalesu kadacana")
    claude, log = fake_claude(tmp_path, answer=bad)
    d = done(ask(cli_pipeline(claude), "How do I work without worrying?"))
    first, second = calls(log)
    retry_prompt = second["argv"][second["argv"].index("-p") + 1]
    assert "ascii_sanskrit" in retry_prompt and "Previous answer:" in retry_prompt
    assert d.metrics["attempts"] == 2 and d.metrics["redacted"]
    assert "phalesu" not in json.dumps(d.blocks)


def test_cli_missing_binary_is_service_unavailable(tmp_path):
    ev = ask(cli_pipeline(str(tmp_path / "no-such-claude")), "How do I work without worrying?")
    assert ev[-1].code == "service_unavailable" and "no-such" not in ev[-1].message


# ------------------------------------------------------------------ MCP server lean mode

def test_mcp_server_lean_mode(monkeypatch):
    from gita_search import server
    monkeypatch.setenv("GITA_LEAN_RESULTS", "1")
    v = server.get_verse("2.47")
    assert set(v) == {"id", "speaker", "addressee", "chapter", "translation", "context"}
    r = server.get_range(2, 46, 47)
    assert [x["id"] for x in r] == ["2.46", "2.47"] and "sanskrit" not in r[0]
    k = server.keyword_search("fruit of action", limit=3)
    assert k and set(k[0]) == {"rank", "id", "speaker", "chapter", "translation", "context"}
    monkeypatch.delenv("GITA_LEAN_RESULTS")
    assert "sanskrit" in server.get_verse("2.47")  # full records by default


def test_mcp_server_passes_rewrite_context(monkeypatch):
    from gita_search import server
    monkeypatch.setenv("GITA_REWRITE_CONTEXT", json.dumps(["User: my sister", "User: what should she do?"]))
    assert server._rewrite_context() == ["User: my sister", "User: what should she do?"]
    monkeypatch.setenv("GITA_REWRITE_CONTEXT", "not json")
    assert server._rewrite_context() is None
