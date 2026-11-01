"""Agent loop: tool-round cap with a forced final answer, per-answer metrics, and the
stored-text rule (validator + prompt). Uses a fake `claude` executable: no network."""

import json
import os
import stat
import sys
import textwrap

from agent import SYSTEM_PROMPT, answer
from agent.claude_cli import ClaudeCLIAgent, parse_stream
from agent.prompt import FINAL_ANSWER_PROMPT, MAX_TOOL_ROUNDS
from validator import REDACTION, validate
from validator.checks import redact

GOOD = """\
Yes, the Gita addresses this directly.

**Relevant verses:**

{{verse:2.47}}

**Interpretation (not scripture):** Focus on the work, not the reward.
"""


def _fake_claude(tmp_path, rounds_wanted, final_text=GOOD):
    """A `claude` stand-in that emits stream-json: `rounds_wanted` tool rounds, then an answer,
    honouring --max-turns like the real CLI (stops with error_max_turns)."""
    log = tmp_path / "calls.jsonl"
    script = tmp_path / "claude"
    script.write_text(textwrap.dedent(f"""\
        #!{sys.executable}
        import json, sys
        a = sys.argv[1:]
        open({str(log)!r}, "a").write(json.dumps(a) + "\\n")
        max_turns = int(a[a.index("--max-turns") + 1])
        resumed = "--resume" in a
        def emit(d): print(json.dumps(d))
        usage = {{"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100,
                  "cache_creation_input_tokens": 0}}
        if resumed:
            emit({{"type": "assistant", "message": {{"id": "f", "content": [{{"type": "text", "text": "x"}}]}}}})
            emit({{"type": "result", "subtype": "success", "is_error": False, "result": {final_text!r},
                   "usage": usage, "total_cost_usd": 0.01, "duration_api_ms": 100}})
            sys.exit(0)
        import os
        if os.environ.get("GITA_USAGE_LOG"):  # what the MCP server's query rewriter would log
            open(os.environ["GITA_USAGE_LOG"], "a").write(json.dumps({{"kind": "rewrite",
                "cost_usd": 0.002, "tokens": {{"input_tokens": 1, "output_tokens": 1}}}}) + "\\n")
        n = min({rounds_wanted}, max_turns)
        for i in range(n):
            emit({{"type": "assistant", "message": {{"id": f"m{{i}}", "content": [
                {{"type": "tool_use", "name": "mcp__gita__get_verse", "input": {{"id": "2.47"}}}},
                {{"type": "tool_use", "name": "mcp__gita__get_range", "input": {{}}}}]}}}})
        if {rounds_wanted} >= max_turns:
            emit({{"type": "result", "subtype": "error_max_turns", "is_error": True, "result": None,
                   "usage": usage, "total_cost_usd": 0.05, "duration_api_ms": 900}})
        else:
            emit({{"type": "result", "subtype": "success", "is_error": False, "result": {final_text!r},
                   "usage": usage, "total_cost_usd": 0.05, "duration_api_ms": 900}})
        """))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script), log


def _calls(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_answer_within_limit_is_not_forced(tmp_path):
    claude, log = _fake_claude(tmp_path, rounds_wanted=3)
    agent = ClaudeCLIAgent(claude_bin=claude)
    assert agent("q") == GOOD
    calls = _calls(log)
    assert len(calls) == 1 and calls[0][calls[0].index("--max-turns") + 1] == str(MAX_TOOL_ROUNDS)
    st = agent.last_call
    assert st["tool_rounds"] == 3 and len(st["tool_calls"]) == 6 and not st["forced_final_answer"]


def test_limit_forces_final_answer_without_tools(tmp_path):
    claude, log = _fake_claude(tmp_path, rounds_wanted=20)
    agent = ClaudeCLIAgent(claude_bin=claude)
    assert agent("q") == GOOD
    main, final = _calls(log)
    session = main[main.index("--session-id") + 1]
    assert final[final.index("--resume") + 1] == session
    assert final[1] == FINAL_ANSWER_PROMPT
    assert "--disallowedTools" in final and "--allowedTools" not in final
    st = agent.last_call
    assert st["forced_final_answer"] and st["tool_rounds"] == MAX_TOOL_ROUNDS
    assert st["cost_usd"] == 0.062 and st["agent_cost_usd"] == 0.06
    assert st["rewrite"]["calls"] == 1 and st["tokens"]["input_tokens"] == 21


def test_runner_logs_metrics_per_answer(tmp_path):
    claude, _ = _fake_claude(tmp_path, rounds_wanted=20)
    res = answer("q", agent=ClaudeCLIAgent(claude_bin=claude))
    m = res.log_record()["metrics"]
    assert m["attempts"] == 1 and m["tool_rounds"] == MAX_TOOL_ROUNDS
    assert m["tool_calls"] == 2 * MAX_TOOL_ROUNDS and m["forced_final_answer"]
    assert m["cost_usd"] == 0.062 and m["rewrite_calls"] == 1 and m["rewrite_cost_usd"] == 0.002
    assert m["total_tokens"] == 2 * 115 + 2 and m["seconds"] >= 0


def test_metrics_with_stub_agent_have_time_only():
    res = answer("q", agent=lambda _p: GOOD)
    m = res.metrics
    assert m["attempts"] == 1 and m["tool_calls"] == 0 and m["cost_usd"] == 0 and m["seconds"] >= 0


def test_parse_stream_counts_parallel_calls_as_one_round():
    lines = [{"type": "assistant", "message": {"id": "a", "content": [{"type": "tool_use", "name": "x", "input": {}}]}},
             {"type": "assistant", "message": {"id": "a", "content": [{"type": "tool_use", "name": "y", "input": {}}]}},
             {"type": "result", "subtype": "success", "result": "ok", "usage": {}, "total_cost_usd": 0}]
    out = parse_stream("\n".join(json.dumps(x) for x in lines))
    assert out["tool_rounds"] == 1 and len(out["tool_calls"]) == 2


# ---------------------------------------------------------------- stored-text rule

STORED_TEXT_TALK = [
    "The stored transliteration of 11.32 may contain a small error, because one word doesn't fully match the Devanagari.",
    "The stored Sanskrit of 4.6 may contain a typo.",
    "(In the stored Devanagari of 16.9, the first word may contain a typo.)",
    "The stored transliteration of 1.8 doesn't match its Devanagari in the second half.",
    "There is a misprint in verse 2.3.",
    "The transliteration doesn't match the Devanagari here.",
    "In our database this verse names Jayadratha.",
]
FINE = [
    "Krishna says to act without craving the reward (see 2.47).",
    "Desire leads to anger, and anger to confusion; that is the chain in 2.62-2.63.",
    "Mistakes made in anger are hard to undo; the text asks for steadiness.",
    "The record of his deeds is clear.",
    "Data on stress suggests people worry about outcomes.",
]


def test_validator_flags_stored_text_talk():
    for s in STORED_TEXT_TALK:
        assert any(i.code == "data_issue" and i.severity == "error" for i in validate(s).issues), s


def test_validator_leaves_ordinary_prose_alone():
    for s in FINE:
        assert not any(i.code == "data_issue" for i in validate(s).issues), s


def test_stored_text_sentence_removed_silently():
    text = GOOD.replace("Focus on the work, not the reward.",
                        "Focus on the work. The stored Sanskrit of 2.47 may contain a typo. Not the reward.")
    out = redact(text, validate(text))
    assert "typo" not in out and REDACTION not in out and "Focus on the work. Not the reward." in out


def test_runner_retries_then_removes_stored_text_talk_without_note():
    bad = GOOD.replace("Focus on the work", "The stored text of 2.47 has a typo. Focus on the work")
    agent_answers = [bad, bad]
    res = answer("q", agent=lambda _p: agent_answers.pop(0), retries=1)
    assert "typo" not in res.final and not res.redacted and "removed" not in res.final


def test_prompt_has_the_new_rules():
    p = SYSTEM_PROMPT
    assert "report_data_issue" in p and "Never mention typos" in p
    assert f"at most {MAX_TOOL_ROUNDS} rounds" in p
    assert "every part of the question" in p.lower() or "Every part of the question" in p
    assert "neighbouring verses" in p
