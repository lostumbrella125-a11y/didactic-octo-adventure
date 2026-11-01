"""Stand-in for gita_search.rewrite.ClaudeRewriter that calls the Claude Code CLI instead of the SDK.

The eval container has no ANTHROPIC_API_KEY, only an authenticated `claude` CLI. Everything that
affects the output is the same as ClaudeRewriter: model, SYSTEM_PROMPT, user message
("Situation: ..."), JSON schema, low effort, and clean_rewrites(). No tools are available to it.
"""
import json, subprocess, tempfile
from gita_search.rewrite import SYSTEM_PROMPT, _SCHEMA, DEFAULT_MODEL, RewriteError, clean_rewrites


class CLIRewriter:
    def __init__(self, model=DEFAULT_MODEL, tries=3):
        self.model, self.tries, self.cache, self.log = model, tries, {}, {}

    def __call__(self, query):
        if query in self.cache:
            return list(self.cache[query])
        last = None
        for _ in range(self.tries):
            with tempfile.TemporaryDirectory() as tmp:
                p = subprocess.run(
                    ["claude", "-p", f"Situation: {query}", "--model", self.model,
                     "--system-prompt", SYSTEM_PROMPT, "--tools", "", "--setting-sources", "",
                     "--effort", "low", "--json-schema", json.dumps(_SCHEMA),
                     "--output-format", "json", "--no-session-persistence"],
                    cwd=tmp, capture_output=True, text=True, timeout=300)
            try:
                out = json.loads(p.stdout)
                so = out.get("structured_output")
                if so is None:
                    so = json.loads(out["result"])
                rewrites = clean_rewrites(query, so["queries"])
                if rewrites:
                    self.cache[query] = rewrites
                    self.log[query] = {"raw": so["queries"], "cost_usd": out.get("total_cost_usd")}
                    return list(rewrites)
            except Exception as e:  # retry
                last = f"{e}: {p.stdout[-300:]} {p.stderr[-300:]}"
        raise RewriteError(f"CLI rewriting failed for {query!r}: {last}")
