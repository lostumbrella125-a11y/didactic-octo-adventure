"""Runner: question -> agent -> validator -> renderer, with a fake agent (no network)."""

import json

from agent import SYSTEM_PROMPT, answer
from agent.__main__ import main
from validator import REDACTION

GOOD = """\
Yes, the Gita addresses this directly.

**Relevant verses:**

{{verse:2.47}}

**Interpretation (not scripture):** Focus on the work, not the reward.
"""
BAD = 'The Gita says "Thy business is with the action only" and that is that.'


class FakeAgent:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.answers.pop(0)


def test_good_answer_rendered():
    agent = FakeAgent(GOOD)
    res = answer("What should I focus on?", agent=agent)
    assert len(agent.prompts) == 1
    assert "{{" not in res.final
    assert "Thy business is with the action only, never with its fruits" in res.final
    assert res.cited == ["2.47"] and not res.redacted


def test_bad_answer_retried_with_feedback():
    agent = FakeAgent(BAD, GOOD)
    res = answer("q?", agent=agent)
    assert len(agent.prompts) == 2
    retry = agent.prompts[1]
    assert "besant_quote" in retry and "2.47" in retry and "{{verse:ID}}" in retry
    assert BAD in retry and "Question: q?" in retry
    assert not res.redacted and len(res.attempts) == 2


def test_still_bad_after_retries_is_redacted():
    agent = FakeAgent(BAD, BAD)
    res = answer("q?", agent=agent)
    assert res.redacted
    assert "Thy business" not in res.final
    assert REDACTION in res.final


def test_render_events_reported():
    res = answer("q?", agent=FakeAgent("{{verse:2.99}}\n{{quote:6.38|is destroyed like a rent cloud}}\n"
                                       "Interpretation: x"))
    assert [e.kind for e in res.render_events] == ["invalid_id", "quote_mismatch"]
    assert res.cited == ["6.38"]


def test_cli_render_only(tmp_path, capsys):
    f = tmp_path / "a.md"
    f.write_text(GOOD)
    log = tmp_path / "log.jsonl"
    assert main(["--render-only", str(f), "--log-file", str(log)]) == 0
    assert "Bhagavad Gita 2.47" in capsys.readouterr().out
    rec = json.loads(log.read_text())
    assert rec["cited"] == ["2.47"] and rec["attempts"] == [GOOD]


def test_system_prompt_rules():
    p = SYSTEM_PROMPT
    for s in ("{{verse:2.47}}", "{{verse:2.62-2.63}}", "{{quote:16.21|Triple is the gate of this hell}}",
              "Never \"correct\" the stored text", "Interpretation (not scripture)",
              "directly addresses the question"):
        assert s in p, s
