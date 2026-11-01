# Model comparison (CLI backend)

Which model should each LLM call in the answer pipeline use? Three configurations, all run through
the pipeline's `cli` backend (the Claude Code CLI). `ANTHROPIC_API_KEY` is removed from the
environment before a run starts, and `GITA_REWRITER=cli` is set, so no call goes to the API directly.

Results: `eval/results/model-compare-2026-11-01/`. Scores: `eval/scores/model-compare-2026-11-01/`.
Dashboard: `reports/model-compare-2026-11-01.html`. Answers to read side by side: `eval/model-compare.md`.

## Which model each LLM call uses

The pipeline makes three kinds of model call:

| Call | Code path (cli backend) | Model before this change | Setting now |
|---|---|---|---|
| **Agent loop**, with its validator retry and the forced final answer after 8 tool rounds | `CliSession._run_agent` → `ClaudeCLIAgent` → `claude -p --model <model>` with the gita MCP server | `PipelineConfig.model` (`GITA_AGENT_MODEL`, default `claude-opus-5-5`) | unchanged: `model` / `GITA_AGENT_MODEL` |
| **Query rewriting** (inside `hybrid_search`, which runs in the MCP server the agent starts) | `CLIRewriter` → `claude -p --model <m> --effort low --json-schema ...` | `GITA_REWRITE_MODEL` read by the MCP server process (default `claude-opus-5-5`). The cli backend didn't set it, so it came from whatever environment the server process had, not from the pipeline config | `rewrite_model` / `GITA_REWRITE_MODEL`, passed to the MCP server by the cli backend (default: `model`) |
| **Direct-lookup shortcut** (the question is only a verse reference: one call, no tools), with its validator retry | `CliSession._complete` → `claude -p --model <m> --max-turns 1` | always the agent's `model` | `direct_model` / `GITA_DIRECT_MODEL` (default: `model`) |

So before this change all three used `claude-opus-5-5`.

**Can the CLI backend set a model per call? Yes.** Every call is its own `claude -p` process with
its own `--model`, so nothing stops the calls from using different models. The pipeline just didn't
expose it: the direct lookup was tied to the agent's model, and the rewriting model could only be
set through a process-wide environment variable. This PR adds `rewrite_model` and `direct_model` to
`PipelineConfig` (both default to `model`, so behaviour is unchanged unless they are set) and wires them
through both backends. On the `api` backend, Haiku requests don't send the server-side `fallbacks`
parameter (Haiku has no server-side refusal fallback). Because per-call models work, configuration C below was run.

The CLI also reports usage per model (`modelUsage`) for every process. The pipeline now keeps it
(`Done.metrics.tokens_by_model`, and `rewrite_tokens_by_model` for the rewriting share), so each
configuration's tokens can be priced per model. In these runs the CLI called no model other than
the configured ones (no hidden helper calls).

## Configurations

| | Agent loop | Query rewriting | Direct lookup |
|---|---|---|---|
| A (current) | claude-opus-5-5 | claude-opus-5-5 | claude-opus-5-5 |
| B | claude-haiku-5-5 | claude-haiku-5-5 | claude-haiku-5-5 |
| C | claude-opus-5-5 | claude-haiku-5-5 | claude-haiku-5-5 |

Everything else is the same: prompts, tools (lean results), validator, one retry, redaction, renderer,
answer builder. Efforts are the CLI's defaults for the agent and the direct lookup, and `low` for
rewriting (as before).

## Method

1. English eval, 50 questions, for each configuration (`run.py --config X --questions eval/questions.json`).
2. Scored with `eval/score.py` and the hidden answer key (`origin/eval-key`, read only, never merged).
   English pass bar (the one used before, see VERIFICATION.md): grounding failures 0, must-have recall ≥ 95%,
   not_addressed 5/5, no answer mentioning typos or stored text.
3. Multilingual eval (20 questions × 9 language sets) **only for configurations that pass the English bar**,
   scored with `eval/multilingual/score_ml.py` against the same configuration's English run. Pass bar per
   language set: 0 grounding failures, every answer in the correct language, every question answered, recall
   within 10 points of English.
4. Reported per configuration: tool calls, validator rejections (attempts the validator sent back) and redactions.
5. **Cost is an estimate:** tokens per model from the CLI runs × the current Anthropic API list price
   (`pipeline.usage.PRICES`, checked against the pricing page on 2026-11-01: Opus 5.5 $4 / $20 per MTok input /
   output, $0.20 cache read; Haiku 5.5 $0.10 / $0.50, $0.01 cache read, at the ≤100K-token prompt rate). Cache writes
   are priced at the 5-minute rate (1.25× input), which is how the production `api` backend caches. The CLI writes
   1-hour cache entries (2× input), so `est_cost_usd_1h_cache_writes` in the results gives that price as well. The
   CLI's own time and cost figures are not reported anywhere.

Run A (retrieval only) is not part of this comparison; `run_a` is copied from r3 so `score.py` has its field.

## Reproduce

```bash
for c in A B C; do
  python3 eval/model_compare/run.py --config $c --questions eval/questions.json \
      --out eval/results/model-compare-2026-11-01/$c/run-en.json --workers 3
done
git show origin/eval-key:eval/answer_key.json > /tmp/answer_key.json   # read only; never commit
python3 eval/model_compare/compare.py score --key /tmp/answer_key.json
# then, for each configuration that passes the English bar:
for code in hi hi-Latn ta te kn ml mr bn gu; do
  python3 eval/model_compare/run.py --config A --questions eval/multilingual/questions.$code.json \
      --out eval/results/model-compare-2026-11-01/A/ml/run-$code.json --workers 4
done
python3 eval/model_compare/compare.py score --key /tmp/answer_key.json
python3 eval/model_compare/compare.py report --recommendation eval/model_compare/recommendation.md
```
