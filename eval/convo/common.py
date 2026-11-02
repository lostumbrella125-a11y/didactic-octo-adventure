"""Shared helpers for the conversation benchmark: paths, scenarios, the hidden key, `claude -p` calls
and token pricing. No product code is changed; product modules are only imported read-only."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCENARIOS = HERE / "scenarios.json"
RUNS = HERE / "runs"
HELDOUT_DIR = ROOT / "var" / "convo-heldout"  # gitignored: held-out transcripts never land on main
KEY_REF = "origin/eval-key:eval/convo/key.json"

# Anthropic API list prices, USD per MTok: (input, output, cache read). Same table as the product
# (src/pipeline/usage.py), read from there so a price change is picked up in one place.
import sys  # noqa: E402

sys.path.insert(0, str(ROOT / "src"))
from pipeline.usage import DEFAULT_PRICE_MODEL, PRICES  # noqa: E402

CACHE_WRITE_5M = 1.25
CACHE_WRITE_1H = 2.0
TOKEN_FIELDS = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")


def load_scenarios() -> list[dict]:
    return json.loads(SCENARIOS.read_text())["scenarios"]


def load_key(path: str | None = None) -> dict:
    """The hidden half (personas, goals, beats, expected verses). Read from the eval-key branch with
    `git show` (fetch it first: `git fetch origin eval-key`), or from --key PATH."""
    if path:
        return json.loads(Path(path).read_text())["scenarios"]
    try:
        out = subprocess.run(["git", "show", KEY_REF], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError as e:
        raise SystemExit(f"cannot read {KEY_REF}: {e.stderr.strip()} (run `git fetch origin eval-key` or pass --key)") from e
    return json.loads(out)["scenarios"]


# ------------------------------------------------------------------ pricing
def tokens_from_model_usage(mu: dict) -> dict[str, int]:
    """One model's entry of the CLI's `modelUsage` -> our token classes (cache writes split by TTL)."""
    write = int(mu.get("cacheCreationInputTokens") or 0)
    w5 = int(mu.get("cacheCreationEphemeral5mInputTokens") or 0)
    w1 = int(mu.get("cacheCreationEphemeral1hInputTokens") or 0)
    if w5 + w1 != write:  # older CLI without the split: the CLI writes 1-hour entries
        w5, w1 = 0, write
    return {"input": int(mu.get("inputTokens") or 0), "output": int(mu.get("outputTokens") or 0),
            "cache_read": int(mu.get("cacheReadInputTokens") or 0), "cache_write_5m": w5, "cache_write_1h": w1}


def price(model: str, t: dict) -> dict:
    """Estimated API cost of `t` tokens on `model`.
    est_usd: cache writes priced at the TTL the CLI actually used (5m 1.25x, 1h 2x input).
    est_5m_usd: every cache write priced at the 5-minute rate (what the production SDK backend writes)."""
    inp, out, read = PRICES.get(model, PRICES[DEFAULT_PRICE_MODEL])
    base = t.get("input", 0) * inp + t.get("output", 0) * out + t.get("cache_read", 0) * read
    w5, w1 = t.get("cache_write_5m", 0), t.get("cache_write_1h", 0)
    return {"est_usd": (base + w5 * inp * CACHE_WRITE_5M + w1 * inp * CACHE_WRITE_1H) / 1e6,
            "est_5m_usd": (base + (w5 + w1) * inp * CACHE_WRITE_5M) / 1e6,
            "priced_as": model if model in PRICES else DEFAULT_PRICE_MODEL}


def usage_from_result(result: dict) -> dict:
    """{models: {model: tokens}, tokens: summed, est_usd, est_5m_usd, cli_cost_usd} from a CLI JSON result."""
    models = {m: tokens_from_model_usage(mu) for m, mu in (result.get("modelUsage") or {}).items()}
    return summarise_models(models, cli_cost=result.get("total_cost_usd"))


def summarise_models(models: dict[str, dict], cli_cost: float | None = None) -> dict:
    tokens = dict.fromkeys(TOKEN_FIELDS, 0)
    est = est5 = 0.0
    for m, t in models.items():
        for k in TOKEN_FIELDS:
            tokens[k] += t.get(k, 0)
        p = price(m, t)
        est += p["est_usd"]
        est5 += p["est_5m_usd"]
    return {"models": models, "tokens": tokens, "total_tokens": sum(tokens.values()),
            "est_usd": round(est, 6), "est_5m_usd": round(est5, 6),
            "cli_cost_usd": round(float(cli_cost), 6) if cli_cost is not None else None}


def add_usage(a: dict | None, b: dict | None) -> dict:
    models: dict[str, dict] = {}
    cli = 0.0
    any_cli = False
    for u in (a, b):
        if not u:
            continue
        for m, t in (u.get("models") or {}).items():
            cur = models.setdefault(m, dict.fromkeys(TOKEN_FIELDS, 0))
            for k in TOKEN_FIELDS:
                cur[k] += t.get(k, 0)
        if u.get("cli_cost_usd") is not None:
            cli += u["cli_cost_usd"]
            any_cli = True
    return summarise_models(models, cli if any_cli else None)


# ------------------------------------------------------------------ claude -p
class ClaudeError(RuntimeError):
    pass


def claude_json(prompt: str, system: str, schema: dict, model: str, effort: str | None = None,
                timeout: float = 300, tries: int = 3, claude_bin: str | None = None) -> tuple[dict, dict]:
    """One `claude -p` call with no tools and a JSON schema. Returns (structured_output, usage).
    Runs in an empty temp dir with no settings or MCP servers, so nothing from this repo leaks in."""
    claude_bin = claude_bin or os.environ.get("CONVO_CLAUDE_BIN", "claude")
    cmd = [claude_bin, "-p", prompt, "--model", model, "--system-prompt", system, "--tools", "",
           "--setting-sources", "", "--strict-mcp-config", "--json-schema", json.dumps(schema),
           "--output-format", "json", "--no-session-persistence"]
    if effort:
        cmd += ["--effort", effort]
    last = ""
    for attempt in range(tries):
        with tempfile.TemporaryDirectory(prefix="convo-") as tmp:
            try:
                p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=timeout,
                                   stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                last = f"timed out after {timeout}s"
                continue
        try:
            out = json.loads(p.stdout)
        except ValueError:
            last = f"no JSON (exit {p.returncode}): {p.stderr[-500:]}"
            time.sleep(2 * (attempt + 1))
            continue
        so = out.get("structured_output")
        if out.get("is_error") or not isinstance(so, dict):
            last = f"{out.get('subtype')}: {str(out.get('result'))[:300]}"
            time.sleep(2 * (attempt + 1))
            continue
        return so, usage_from_result(out)
    raise ClaudeError(f"claude -p failed after {tries} tries: {last}")


# ------------------------------------------------------------------ transcripts
def reply_as_seen(blocks: list[dict] | None, error: dict | None = None) -> str:
    """The bot's reply as the user reads it: text blocks, and each verse card shown as its id,
    speaker, Besant English and the card's one-line explanation (Sanskrit omitted for brevity)."""
    if error:
        return f"[the app showed an error: {error.get('message') or error.get('code')}]"
    parts = []
    for b in blocks or []:
        if b.get("type") == "verse":
            c = b.get("card") or {}
            line = (f"[Verse card {c.get('id')} — {c.get('speaker')} to {c.get('addressee')}. "
                    f"English (Besant 1922): {c.get('translation', '').strip()}]")
            if c.get("meaning"):
                line += f"\n{c['meaning'].strip()}"
            parts.append(line)
        elif b.get("type") == "text" and (b.get("markdown") or "").strip():
            parts.append(b["markdown"].strip())
    return "\n\n".join(parts)


def transcript_text(turns: list[dict], user_label: str = "USER", bot_label: str = "BOT") -> str:
    out = []
    for t in turns:
        out.append(f"--- Turn {t['turn']} ---\n{user_label}: {t['user']}")
        if t.get("reply_seen") is not None:
            out.append(f"{bot_label}: {t['reply_seen']}")
    return "\n\n".join(out)
