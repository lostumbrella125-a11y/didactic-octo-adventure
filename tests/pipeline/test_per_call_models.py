"""Per-call models: the agent loop, query rewriting and the direct-lookup shortcut can each use their
own model (PipelineConfig.model / rewrite_model / direct_model), on both backends. Token usage is
recorded per model (Usage.by_model; the CLI reports it in `modelUsage`). No network."""

from __future__ import annotations

import json
import stat
import sys
import textwrap

from pipeline_helpers import FakeAnthropic, ask, done, good_answer, text_msg

from agent.claude_cli import _read_usage, merge_model_tokens, model_tokens
from gita_search import GitaSearch
from pipeline.api_backend import ApiBackend
from pipeline.config import PipelineConfig
from pipeline.core import GitaPipeline, make_backend
from pipeline.usage import Usage, estimate_cost
from render import default_store

GOOD = good_answer(verses=("2.47",))


def fake_claude(tmp_path):
    """Records each call's --model and GITA_REWRITE_MODEL; reports modelUsage under --model."""
    log = tmp_path / "calls.jsonl"
    script = tmp_path / "claude"
    script.write_text(textwrap.dedent(f"""\
        #!{sys.executable}
        import json, os, sys
        a = sys.argv[1:]
        model = a[a.index("--model") + 1]
        open({str(log)!r}, "a").write(json.dumps({{"model": model, "mcp": "--mcp-config" in a,
            "rewrite_model": os.environ.get("GITA_REWRITE_MODEL")}}) + "\\n")
        usage = {{"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100,
                  "cache_creation_input_tokens": 7}}
        mu = {{model: {{"inputTokens": 10, "outputTokens": 5, "cacheReadInputTokens": 100,
                        "cacheCreationInputTokens": 7, "cacheCreationEphemeral1hInputTokens": 7}}}}
        res = {{"type": "result", "subtype": "success", "is_error": False, "result": {GOOD!r},
                "usage": usage, "modelUsage": mu, "total_cost_usd": 0.01}}
        if "--mcp-config" in a:
            print(json.dumps({{"type": "assistant", "message": {{"id": "m1", "content": [
                {{"type": "tool_use", "name": "mcp__gita__hybrid_search", "input": {{"query": "x"}}}}]}}}}))
        print(json.dumps(res), flush=True)
        """))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script), log


def cli_pipeline(claude_bin, **kw):
    cfg = PipelineConfig(backend="cli", claude_bin=claude_bin, timeout_s=60, **kw)
    store = default_store()
    return GitaPipeline(cfg, make_backend(cfg, store), store)


def calls(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_config_reads_per_call_models_from_env():
    cfg = PipelineConfig.from_env({"GITA_AGENT_MODEL": "claude-opus-5-5", "GITA_REWRITE_MODEL": "claude-haiku-5-5",
                                   "GITA_DIRECT_MODEL": "claude-haiku-5-5"})
    assert (cfg.model, cfg.rewrite_model, cfg.direct_model) == ("claude-opus-5-5", "claude-haiku-5-5",
                                                                 "claude-haiku-5-5")
    assert PipelineConfig.from_env({}).rewrite_model is None  # default: same as the agent model


def test_cli_defaults_every_call_to_the_agent_model(tmp_path):
    claude, log = fake_claude(tmp_path)
    pipe = cli_pipeline(claude, model="claude-haiku-5-5")
    done(ask(pipe, "How do I deal with anger?"))
    done(ask(pipe, "2.47"))
    agent, direct = calls(log)
    assert agent == {"model": "claude-haiku-5-5", "mcp": True, "rewrite_model": "claude-haiku-5-5"}
    assert direct["model"] == "claude-haiku-5-5" and not direct["mcp"]


def test_cli_per_call_models_and_tokens_by_model(tmp_path):
    claude, log = fake_claude(tmp_path)
    pipe = cli_pipeline(claude, model="claude-opus-5-5", rewrite_model="claude-haiku-5-5",
                        direct_model="claude-haiku-5-5")
    d_agent = done(ask(pipe, "How do I deal with anger?"))
    d_direct = done(ask(pipe, "BG 2.47"))
    agent, direct = calls(log)
    assert agent["model"] == "claude-opus-5-5" and agent["rewrite_model"] == "claude-haiku-5-5"
    assert direct["model"] == "claude-haiku-5-5" and not direct["mcp"]
    assert set(d_agent.metrics["tokens_by_model"]) == {"claude-opus-5-5"}
    assert set(d_direct.metrics["tokens_by_model"]) == {"claude-haiku-5-5"}
    assert d_direct.metrics["tokens_by_model"]["claude-haiku-5-5"]["cache_creation_1h"] == 7


def test_rewrite_usage_lines_are_counted_per_model(tmp_path):
    log = tmp_path / "usage.jsonl"
    log.write_text(json.dumps({"kind": "rewrite", "model": "claude-haiku-5-5", "cost_usd": 0.001,
                               "tokens": {"input_tokens": 3, "output_tokens": 2},
                               "model_usage": {"claude-haiku-5-5": {"inputTokens": 3, "outputTokens": 2}}}) + "\n"
                   + json.dumps({"kind": "rewrite", "model": "claude-opus-5-5", "cost_usd": 0.01,
                                 "tokens": {"input_tokens": 4, "output_tokens": 1}}) + "\n")
    r = _read_usage(log)
    assert r["calls"] == 2
    assert r["model_tokens"]["claude-haiku-5-5"]["input"] == 3
    assert r["model_tokens"]["claude-opus-5-5"]["output"] == 1  # old line without model_usage


def test_model_tokens_merge():
    a = model_tokens({"m": {"inputTokens": 1, "outputTokens": 2}})
    assert merge_model_tokens(a, a)["m"]["output"] == 4


def test_api_direct_lookup_uses_direct_model_without_fallbacks():
    client = FakeAnthropic([text_msg(GOOD, model="claude-haiku-5-5")])
    cfg = PipelineConfig(backend="api", timeout_s=30)
    backend = ApiBackend("claude-opus-5-5", GitaSearch(rewrite=False), client=client, rewrite=False,
                         direct_model="claude-haiku-5-5")
    d = done(ask(GitaPipeline(cfg, backend, default_store()), "2.47"))
    call = client.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in call  # no server-side fallback on Haiku
    assert d.metrics["model"] == "claude-opus-5-5"  # the agent model; the served model was the direct one
    assert set(d.metrics["tokens_by_model"]) == {"claude-haiku-5-5"}


def test_api_rewriter_uses_rewrite_model():
    backend = ApiBackend("claude-opus-5-5", GitaSearch(rewrite=True), client=FakeAnthropic([]), rewrite=True,
                         rewrite_model="claude-haiku-5-5")
    assert backend.rewriter().model == "claude-haiku-5-5"


def test_estimate_cost_prices_each_model():
    toks = {"claude-opus-5-5": {"input": 1_000_000, "output": 0, "cache_read": 0, "cache_creation": 0},
            "claude-haiku-5-5": {"input": 0, "output": 1_000_000, "cache_read": 1_000_000,
                                 "cache_creation": 1_000_000, "cache_creation_1h": 1_000_000}}
    est = estimate_cost(toks)
    assert est["by_model"] == {"claude-opus-5-5": 4.0, "claude-haiku-5-5": 0.5 + 0.01 + 0.125}
    assert estimate_cost(toks, "as_used")["by_model"]["claude-haiku-5-5"] == 0.5 + 0.01 + 0.2


def test_usage_without_by_model_counts_under_the_call_model():
    u = Usage()
    u.add("claude-haiku-5-5", {"input": 5, "output": 1}, rewrite=True)
    m = u.metrics()
    assert m["tokens_by_model"]["claude-haiku-5-5"]["input"] == 5
    assert m["rewrite_tokens_by_model"]["claude-haiku-5-5"]["output"] == 1
