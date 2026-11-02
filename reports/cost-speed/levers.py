#!/usr/bin/env python3
"""Cost/time attribution and lever estimates from profile-A1.json + offline-A1.json.

    python3 reports/cost-speed/levers.py > reports/cost-speed/levers-A1.json

All prices are Opus 5.5 API list prices per token (src/pipeline/usage.py), cache writes 1.25 x input.
Token counts are from the CLI run; the SDK (real API) baseline is from eval/results/run-sdk-2026-11-02.
Every constant that is an assumption is named here and printed in the output.
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from pipeline.usage import PRICES  # noqa: E402

HERE = Path(__file__).resolve().parent
IN, OUT, READ = (x / 1e6 for x in PRICES["claude-opus-5-5"])
WRITE = IN * 1.25
H_IN, H_OUT, H_READ = (x / 1e6 for x in PRICES["claude-haiku-5-5"])

# measured constants
CHARS_PER_TOKEN_ANSWER = 2.44   # Haiku/Opus echo calibration of 4 answers (scratch run, see md)
CHARS_PER_TOKEN_TOOL = 2.28     # tool-result chars / next-round cache write, 69 rounds of this run
SDK_COST = 0.038                # SDK run 1 (real API, production config), English mean per answer
SDK_SECONDS = 12.5              # same run, mean time per answer
S_PER_1K_OUT = 10.5             # SDK runs: regression of answer time on output tokens (R2 0.86-0.91)
S_PER_ROUND = (0.6, 2.3)        # SDK runs: extra time per tool round, two runs
S_PER_REWRITE = 1.5             # SDK runs: extra time per hybrid_search (rewrite call), two runs
API_REWRITE_TOKENS = (816, 110)  # SDK e2e calls log: rewrite input / output tokens (uncached)

p = json.loads((HERE / "profile-A1.json").read_text())["answers"]
off = json.loads((HERE / "offline-A1.json").read_text())
n = len(p)
total = sum(r["cost_total"] for r in p)
mean = total / n


def share(x: float) -> dict:
    return {"usd_per_answer": round(x, 5), "pct_cli": round(100 * x / mean, 1), "pct_sdk": round(100 * x / SDK_COST, 1)}


# ------------------------------------------------------------------ attribution
agent_rounds = [(r, x) for r in p for x in r["rounds"] if x["call"] == "agent"]
final_out = sum(r["final_output"] for r in p)
text_tok = sum(r["final_text_chars"] for r in p) / CHARS_PER_TOKEN_ANSWER
tool_out = sum(r["toolturn_output"] for r in p)
r1_write = sum(x["cache_creation"] for _, x in agent_rounds if x["n"] == 1)
later_write = sum(x["cache_creation"] for _, x in agent_rounds if x["n"] > 1)
reads = sum(x["cache_read"] for _, x in agent_rounds)
tool_chars = off["tool_results"]["total_chars"]
tool_tok = tool_chars / CHARS_PER_TOKEN_TOOL
kind_cost = {}
for r in p:
    for k, v in r["cost_by_kind"].items():
        kind_cost[k] = kind_cost.get(k, 0) + v
agent_final_out_cost = sum(x["output"] for r, x in agent_rounds if not x["tools"]) * OUT
attribution = {
    "final answer output, visible text (est.)": share(min(text_tok, final_out) * OUT / n),
    "final answer output, hidden thinking (est.)": share(max(0, final_out - text_tok) * OUT / n),
    "tool results written to cache": share(min(tool_tok, later_write) * WRITE / n),
    "first-round prompt write (system + question)": share(r1_write * WRITE / n),
    "other cache writes (earlier turns re-sent)": share(max(0, later_write - tool_tok) * WRITE / n),
    "cache reads (prefix re-read every round)": share(reads * READ / n),
    "tool-call turns output": share(tool_out * OUT / n),
    "query rewrite calls": share(kind_cost.get("rewrite", 0) / n),
    "validator retries": share(kind_cost.get("agent_retry", 0) / n),
}
# direct calls are inside the final-output and first-round lines above only for their output; add
# their input side separately so the lines sum to the mean
direct_in = sum(r["cost_by_kind"].get("direct", 0) for r in p) - sum(r["final_output"] for r in p if r["direct"]) * OUT
attribution["direct-lookup calls, input side"] = share(direct_in / n)
attribution_sum = round(sum(v["usd_per_answer"] for v in attribution.values()), 5)

# ------------------------------------------------------------------ levers
agents = [r for r in p if not r["direct"]]
lev = {}

# 1. shorter answers: interpretation from "medium" (1-2 paragraphs) to about 50 words
interp = st.mean(r["interp_words"] for r in p if r["interp_words"])
chars_per_word = sum(r["final_text_chars"] for r in p) / sum(r["answer_words"] for r in p)
for label, target in (("interp ~50 words (short)", 50), ("interp ~100 words", 100)):
    cut_tok = max(0, interp - target) * chars_per_word / CHARS_PER_TOKEN_ANSWER
    lev[f"shorter answers: {label}"] = {**share(cut_tok * OUT), "output_tokens_saved": round(cut_tok),
                                         "seconds_saved_api": round(cut_tok / 1000 * S_PER_1K_OUT, 1)}

# 2. prefetch: one hybrid_search (with rewrite) before the agent, results in the prompt
hy = off["tool_results"]["per_tool_chars"].get("hybrid_search", 0) / max(1, off["tool_results"]["per_tool_calls"].get("hybrid_search", 1))
pref_tok = hy / CHARS_PER_TOKEN_TOOL
rw_api = API_REWRITE_TOKENS[0] * IN + API_REWRITE_TOKENS[1] * OUT
first_search = sum(1 for r in agents for x in r["rounds"][:1]
                   if x["call"] == "agent" and any(t["name"].endswith("search") for t in x["tools"]))
first_search_only = sum(1 for r in agents for x in r["rounds"][:1]
                        if x["call"] == "agent" and x["tools"] and all(t["name"].endswith("search") for t in x["tools"]))
round1_cost = st.mean(x["cache_read"] * READ + x["output"] * OUT for _, x in agent_rounds if x["n"] == 1)
added = len(agents) * (pref_tok * WRITE + rw_api)
saved = first_search_only * round1_cost
lev["prefetch retrieval before the agent"] = {**share((saved - added) / n), "agent_answers": len(agents),
                                              "first_round_has_search": first_search,
                                              "first_round_search_only": first_search_only,
                                              "prefetch_tokens_added": round(pref_tok)}

# 3. no query rewriting inside agent searches
rw_cli = kind_cost.get("rewrite", 0) / n
rw_per_answer = st.mean(r["rewrites"] for r in p)
lev["skip query rewriting in agent searches"] = {
    **share(rw_cli), "api_equivalent": share(rw_per_answer * rw_api), "rewrite_calls_per_answer": round(rw_per_answer, 2),
    "seconds_saved_api": round(rw_per_answer * S_PER_REWRITE, 1),
    "haiku_rewriter_instead_api": share(rw_per_answer * (API_REWRITE_TOKENS[0] * (IN - H_IN) + API_REWRITE_TOKENS[1] * (OUT - H_OUT)))}

# 4. leaner tool results (fractions of tool-result characters)
fc = off["tool_results"]["field_chars"]
tool_cost = tool_tok * WRITE / n
gr_chars = off["tool_results"]["per_tool_chars"].get("get_range", 0)
meta = fc.get("speaker", 0) + fc.get("addressee", 0) + fc.get("chapter", 0)
fractions = {
    "drop repeated context sentences": off["tool_results"]["repeat_context_chars"] / tool_chars,
    "drop verses already sent": off["tool_results"]["repeat_verse_chars"] / tool_chars,
    "speaker/addressee/chapter once per range (not per verse)": 0.8 * meta / tool_chars,
    "narrower neighbour window (mean 7.1 -> 5 verses)": (1 - 5 / 7.1) * gr_chars / tool_chars,
}
for k, f in fractions.items():
    lev[f"leaner tool results: {k}"] = {**share(f * tool_cost), "fraction_of_tool_text": round(f, 3)}

# 5. fewer rounds: drop one read round from answers with 2+ tool rounds
multi = [r for r in agents if r["tool_rounds"] >= 2]
r2 = [x for r in multi for x in r["rounds"] if x["call"] == "agent" and x["n"] == 2]
per_round = st.mean(x["cache_read"] * READ for x in r2) + st.mean(
    sum(t["result_chars"] for t in x["tools"]) for x in r2) / CHARS_PER_TOKEN_TOOL * WRITE + 30 * OUT
lev["one fewer tool round (answers with 2+ rounds)"] = {**share(len(multi) * per_round / n), "answers_affected": len(multi),
                                                        "seconds_saved_api_mean": [round(len(multi) / n * s, 1) for s in S_PER_ROUND]}

# 6. routing
by_type = {}
for r in p:
    by_type.setdefault(r["type"], []).append(r["cost_total"])
haiku_ratio = 0.0008 / 0.0236  # model-compare B/A, direct-lookup questions (summary-*-en.json)
for t in ("dl", "tp", "sc"):
    c = by_type[t]
    lev[f"route '{t}' questions to Haiku"] = {**share(sum(c) * (1 - haiku_ratio) / n), "questions": len(c),
                                              "mean_cost_opus": round(st.mean(c), 4)}

# 7. caching
cold = 2709 * (WRITE - READ)
lev["direct-lookup shares the agent's cached prefix (API)"] = {"usd_per_cold_direct_lookup": round(cold, 4),
                                                              "upper_bound": share(cold * sum(r["direct"] for r in p) / n)}
lev["CLI-only first-round re-write (not in production)"] = share(
    sum(max(0, x["cache_creation"] - 300) for _, x in agent_rounds if x["n"] == 1 and x["cache_read"] > 0) * WRITE / n)

# extra: wider direct-lookup detection
dl_agent = [r for r in p if r["type"] == "dl" and not r["direct"]]
dl_direct = [r for r in p if r["type"] == "dl" and r["direct"]]
lev["wider direct-lookup detection (verse questions via agent today)"] = {
    **share(len(dl_agent) * (st.mean(r["cost_total"] for r in dl_agent) - st.mean(r["cost_total"] for r in dl_direct)) / n),
    "verse_questions_missed": len(dl_agent), "mean_cost_agent": round(st.mean(r["cost_total"] for r in dl_agent), 4),
    "mean_cost_direct": round(st.mean(r["cost_total"] for r in dl_direct), 4),
    "mean_output_agent": round(st.mean(r["tokens"]["output"] for r in dl_agent)),
    "mean_output_direct": round(st.mean(r["tokens"]["output"] for r in dl_direct))}
lev["lower effort / less thinking (final turn)"] = {**share(max(0, final_out - text_tok) * OUT / n * 0.5),
                                                     "note": "assumes half the estimated thinking tokens go"}

print(json.dumps({
    "constants": {k: v for k, v in globals().items() if k.isupper() and isinstance(v, (int, float, tuple))},
    "baseline": {"cli_mean_usd": round(mean, 5), "sdk_mean_usd": SDK_COST, "n": n,
                 "final_output_tokens_mean": round(final_out / n), "est_text_tokens_mean": round(text_tok / n),
                 "tool_result_tokens_mean": round(tool_tok / n), "interp_words_mean": round(interp),
                 "chars_per_word": round(chars_per_word, 2), "round1_cost_mean": round(round1_cost, 5)},
    "attribution": attribution, "attribution_sum": attribution_sum, "levers": lev}, indent=1))
