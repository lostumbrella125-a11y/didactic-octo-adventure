"""Agent backend: one `claude -p` process with only the gita MCP server.

This is the same setup the 2026-11-01 eval used for Run B (no built-in tools, only mcp__gita__*),
plus the system prompt in prompt.py.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from .prompt import SYSTEM_PROMPT

REPO_ROOT = Path(__file__).resolve().parents[2]
GITA_MCP_SCRIPT = REPO_ROOT / "scripts" / "mcp" / "gita.sh"
DEFAULT_MODEL = os.environ.get("GITA_AGENT_MODEL", "claude-opus-5-5")


class AgentError(RuntimeError):
    pass


class ClaudeCLIAgent:
    def __init__(self, model: str = DEFAULT_MODEL, claude_bin: str = "claude", timeout: int = 600,
                 system_prompt: str = SYSTEM_PROMPT):
        self.model = model
        self.claude_bin = claude_bin
        self.timeout = timeout
        self.system_prompt = system_prompt

    def __call__(self, prompt: str) -> str:
        mcp_config = {"mcpServers": {"gita": {"command": "bash", "args": [str(GITA_MCP_SCRIPT)]}}}
        with tempfile.TemporaryDirectory(prefix="gita-agent-") as tmp:
            cfg = Path(tmp) / "mcp.json"
            cfg.write_text(json.dumps(mcp_config))
            cmd = [
                self.claude_bin, "-p", prompt,
                "--model", self.model,
                "--system-prompt", self.system_prompt,
                "--tools", "",
                "--mcp-config", str(cfg), "--strict-mcp-config",
                "--allowedTools", "mcp__gita__*",
                "--setting-sources", "",
                "--output-format", "json",
                "--no-session-persistence",
            ]
            try:
                proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=self.timeout)
            except FileNotFoundError as e:
                raise AgentError(f"Claude Code CLI not found ({self.claude_bin!r})") from e
            except subprocess.TimeoutExpired as e:
                raise AgentError(f"agent timed out after {self.timeout}s") from e
        try:
            out = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise AgentError(f"agent returned no JSON (exit {proc.returncode}): {proc.stderr[-2000:]}") from e
        if out.get("is_error") or out.get("subtype") != "success":
            raise AgentError(f"agent failed: {out.get('subtype')}: {str(out.get('result'))[:2000]}")
        return out["result"]
