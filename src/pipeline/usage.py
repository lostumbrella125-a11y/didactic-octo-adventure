"""Token usage and cost per answer.

Prices are USD per million tokens (Anthropic first-party API, from the claude-api reference,
cached 2026-10-06). Cache writes use the 5-minute TTL rate (1.25 x input); cache reads the
model's read rate. A model missing from the table is priced as GITA_AGENT_MODEL's default
(claude-opus-5-5) and flagged in the metrics with `cost_estimated_with`.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

# model -> (input, output, cache_read) per MTok
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-opus-5": (5.00, 25.00, 0.50),
    "claude-opus-4-8": (5.00, 25.00, 0.50),
    "claude-opus-4-7": (5.00, 25.00, 0.50),
    "claude-opus-4-6": (5.00, 25.00, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00, 0.20),
    "claude-sonnet-5": (2.00, 10.00, 0.20),
    "claude-sonnet-4-6": (3.00, 15.00, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-haiku-4-5": (1.00, 5.00, 0.10),
    "claude-fable-5-1": (10.00, 50.00, 0.25),
    "claude-fable-5": (10.00, 50.00, 1.00),
}
DEFAULT_PRICE_MODEL = "claude-opus-5-5"
CACHE_WRITE_FACTOR = 1.25
TOKEN_FIELDS = ("input", "output", "cache_read", "cache_creation")
API_FIELDS = {"input": "input_tokens", "output": "output_tokens",
              "cache_read": "cache_read_input_tokens", "cache_creation": "cache_creation_input_tokens"}


def price(model: str, tokens: dict[str, int]) -> tuple[float, bool]:
    """(cost in USD, whether the model was in the table)."""
    known = model in PRICES
    inp, out, read = PRICES.get(model, PRICES[DEFAULT_PRICE_MODEL])
    cost = (tokens.get("input", 0) * inp + tokens.get("output", 0) * out
            + tokens.get("cache_read", 0) * read
            + tokens.get("cache_creation", 0) * inp * CACHE_WRITE_FACTOR) / 1e6
    return cost, known


def tokens_from_api(usage: Any) -> dict[str, int]:
    """SDK usage object (or dict with API field names) -> {input, output, cache_read, cache_creation}."""
    def get(name: str) -> int:
        v = usage.get(name) if isinstance(usage, dict) else getattr(usage, name, 0)
        try:
            return int(v or 0)
        except (TypeError, ValueError):
            return 0
    return {k: get(api) for k, api in API_FIELDS.items()}


def _merge(acc: dict[str, dict[str, int]], add: dict[str, dict[str, int]]) -> None:
    for model, toks in add.items():
        a = acc.setdefault(model, {})
        for k, v in toks.items():
            a[k] = a.get(k, 0) + int(v or 0)


def estimate_cost(tokens_by_model: dict[str, dict[str, int]], cache_write_ttl: str = "5m") -> dict[str, Any]:
    """API list-price estimate for {model: tokens}. Cache writes are priced at the 5-minute rate
    (1.25x input) with cache_write_ttl="5m", or at the TTL each token was written with ("as_used":
    `cache_creation_1h` tokens at 2x input, the rest at 1.25x). Haiku 5.5 is priced at its
    <=100K-token prompt rate. Returns {"usd", "by_model": {model: usd}, "unpriced": [models]}."""
    total, per, unpriced = 0.0, {}, []
    for model, t in tokens_by_model.items():
        if model not in PRICES:
            unpriced.append(model)
        inp, out, read = PRICES.get(model, PRICES[DEFAULT_PRICE_MODEL])
        write = int(t.get("cache_creation", 0))
        w1h = min(write, int(t.get("cache_creation_1h", 0))) if cache_write_ttl == "as_used" else 0
        usd = (int(t.get("input", 0)) * inp + int(t.get("output", 0)) * out + int(t.get("cache_read", 0)) * read
               + (write - w1h) * inp * CACHE_WRITE_FACTOR + w1h * inp * 2.0) / 1e6
        per[model] = round(usd, 6)
        total += usd
    return {"usd": round(total, 6), "by_model": per, "unpriced": unpriced}


@dataclass
class Usage:
    """Accumulates usage over every model call of one answer (agent, retries, query rewriting)."""
    tokens: dict[str, int] = field(default_factory=lambda: dict.fromkeys(TOKEN_FIELDS, 0))
    cost_usd: float = 0.0
    calls: int = 0
    unknown_models: set[str] = field(default_factory=set)
    rewrite_calls: int = 0
    # tokens per model actually called ({model: {input, output, cache_read, cache_creation,
    # cache_creation_1h}}), and the query-rewriting share of them
    by_model: dict[str, dict[str, int]] = field(default_factory=dict)
    rewrite_by_model: dict[str, dict[str, int]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, model: str, tokens: dict[str, int], cost_usd: float | None = None,
            rewrite: bool = False, by_model: dict[str, dict[str, int]] | None = None,
            rewrite_by_model: dict[str, dict[str, int]] | None = None) -> None:
        """`tokens` are this call's totals. `by_model` splits them by the model that used them (the
        CLI reports this); without it they are counted under `model` (and as rewriting when
        `rewrite`). `rewrite_by_model` is the query-rewriting part of `by_model`."""
        if by_model is None:
            by_model = {model: {k: int(tokens.get(k, 0)) for k in TOKEN_FIELDS}}
            if rewrite:
                rewrite_by_model = by_model
        with self._lock:
            _merge(self.by_model, by_model)
            _merge(self.rewrite_by_model, rewrite_by_model or {})
            for k in TOKEN_FIELDS:
                self.tokens[k] += int(tokens.get(k, 0))
            if cost_usd is None:
                cost_usd, known = price(model, tokens)
                if not known:
                    self.unknown_models.add(model)
            self.cost_usd += cost_usd
            self.calls += 1
            if rewrite:
                self.rewrite_calls += 1

    def add_api(self, model: str, usage: Any, rewrite: bool = False) -> None:
        self.add(model, tokens_from_api(usage), rewrite=rewrite)

    def metrics(self) -> dict[str, Any]:
        out: dict[str, Any] = {"tokens": dict(self.tokens), "cost_usd": round(self.cost_usd, 6),
                               "model_calls": self.calls, "rewrite_calls": self.rewrite_calls,
                               "tokens_by_model": {m: dict(t) for m, t in self.by_model.items()},
                               "rewrite_tokens_by_model": {m: dict(t) for m, t in self.rewrite_by_model.items()}}
        if self.unknown_models:
            out["cost_estimated_with"] = DEFAULT_PRICE_MODEL
        return out
