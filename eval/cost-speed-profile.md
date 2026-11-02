# Cost and speed profile: where the time and money go (2026-11-02)

Report only. No product code changed. One profiling run of the 50 English questions on the current
configuration (all calls on Opus 5.5) through the CLI backend (`GITA_AGENT_BACKEND=cli`, no API
key). Every `claude` call was logged and its full output kept, so each answer can be split into model
rounds, tool calls, tool-result sizes and token types. Costs are **tokens × Anthropic API list prices**
(`src/pipeline/usage.py`: Opus 5.5 $4 input / $20 output / $0.20 cache read per MTok, cache writes at
1.25 × input, the 5-minute TTL production uses). The CLI's own cost figure is not used.

## Summary

- **Cost per answer: $0.0515 mean** ($0.048 median, $0.108 max). That matches the earlier model-compare
  run A ($0.0508). Quality in this run: 0 grounding failures, not_addressed 5/5, must-have recall 95.6%
  (earlier CLI runs scored 96.7–97.8%; the misses are life-situation questions, as before).
- **Three things make up ~75% of the cost:**
  1. **Writing the final answer: 36%.** ~930 output tokens in the final turn, of which an estimated ~730 are the
     visible answer (~300 words) and ~200 are hidden thinking. Output is $20/MTok.
  2. **Tool results written to the cache: 28%.** ~2,900 tokens per answer, and 87% of it is `get_range`
     neighbour reading (2.4 calls per answer, 7.1 verses per call on average). A fifth of it is the same
     passage context sentence sent again for each neighbouring verse.
  3. **The first-round prompt write: 17%.** Most of this (~12 points) is a CLI artifact. The CLI re-writes ~1,700
     tokens of prompt on every agent call. The real API writes ~200–700 here (`VERIFICATION.md`, open issue 1).
     So in production the first two items are an even larger share.
- **Time is mostly output tokens.** In the real-API (SDK) runs, answer time ≈ 1 s + **~10.5 s per 1,000 output
  tokens** (R² 0.86–0.91), plus 0.6–2.3 s per extra tool round and ~1.5 s per query rewrite. Answers average
  ~1,050 output tokens, so writing accounts for ~11 of the SDK's 12.5 s. The pipeline sends no text until the
  answer passes validation (`src/pipeline/core.py`), so users wait for the whole generation.
- **Rounds are already low:** 1.4 tool rounds per answer (0–3, never near the 8-round cap), 2.8 tool calls,
  0.34 rewrite calls. The agent usually skips search altogether: in 32 of 46 agent answers the first round is
  `get_range` on passages the model already knows. Only 17 searches ran in 50 answers.
- **Not on the list but worth more than most of it:** 6 of the 10 verse-reference questions ("What does 2.47
  say?", "Quote 3.35 for me.") miss the direct-lookup shortcut and go through the agent at $0.040 instead of
  $0.019, with 2–5 rounds instead of 1.
- **Prefetching retrieval would raise cost** (~+19%), because the agent rarely searches first; the prefetched
  results and their rewrite call would be paid for on almost every answer and save a round in only 3 of 46.

Recommended order (details at the end): (1) widen direct-lookup detection, (2) leaner `get_range` results,
(3) Haiku for query rewriting (already measured as config C), (4) decide answer length (the biggest lever for
both cost and speed, but a product call), (5) test a softer neighbour-reading rule and lower effort in an
eval. Hold off on prefetch and on routing whole question types to Haiku.

## How it was run

- `reports/cost-speed/run.sh A1 8811`: server on the CLI backend with the current defaults (agent, rewrite and
  direct lookup all `claude-opus-5-5`), `eval/api_run.py` over `eval/questions.json` (3 workers, default
  profile: English, `medium` length). Results: `eval/results/cost-speed-2026-11-02/run-A1.json`.
  Scored with `eval/score.py` and the hidden key from `origin/eval-key` (read with `git show`, not committed):
  `eval/scores/cost-speed-2026-11-02/scores-A1.json`.
- `reports/cost-speed/bin/claude` is the model-compare pass-through wrapper, plus it keeps each call's stdout
  (`reports/cost-speed/transcripts/A1/`). The log is `reports/cost-speed/calls/A1.jsonl` (70 calls: 46 agent answers,
  3 agent retries, 4 direct lookups, 17 rewrites; every call matched to its question; no forced final turns).
- `analyze.py` → `profile-A1.json` (per answer, per round). `offline.py` → `offline-A1.json` (tool-result
  anatomy, rewriting-off replay of every agent search, round types; no model calls). `levers.py` →
  `levers-A1.json` (attribution and every estimate below, with its constants). `table.py` → the per-answer table.
- Two token-size constants were measured, not assumed. **Answer text: 2.44 characters per token.** I had Haiku
  and Opus echo four answers verbatim; it came out at 2.2–2.7, the 5.x tokenizer is denser than the usual
  "4 characters". **Tool results (JSON): 2.28 characters per token**, from tool-result size against the next round's
  cache write, over 69 rounds. The thinking estimate (final-turn output minus answer text ÷ 2.44) rests on the
  first constant; thinking text itself is redacted in the transcripts.
- Speed: CLI wall time (20.6 s per answer here) is not production latency. I use rounds, tool calls, rewrite
  calls and output tokens as proxies, and convert them to seconds with a regression on the **SDK runs**
  (`eval/results/run-sdk-2026-11-02/run-sdk-en*.json`, real API, production config, 46 agent answers each).
  Those were measured from a dev machine, not production.

## Baseline per answer

| | Mean per answer | Notes |
|---|---|---|
| Cost (API prices, 5-min cache writes) | **$0.0515** (median $0.048, max $0.108) | SDK real-API run of record: $0.038 |
| Model rounds (sequential model requests, agent + direct) | 2.48 | |
| Tool rounds | 1.42 | 0: 4 answers, 1: 24, 2: 19, 3: 3. The 8-round cap was never reached |
| Tool calls | 2.80 | `get_range` 119, `hybrid_search` 17, `keyword_search` 2, `semantic_search` 1, `report_data_issue` 1 (50 answers) |
| Query-rewrite calls | 0.34 | One per `hybrid_search`; 17 in 50 answers |
| Validator retries | 0.06 | 3 answers (dl-05, tp-02, na-01); 0 redactions |
| Tokens: input / output / cache read / cache write | 6 / 1,049 / 15,331 / 5,483 | |
| Output in the final answer turn | 932 | ≈ 729 visible text + ≈ 203 thinking (est.) |
| Tool-result tokens | ~2,900 | 330k characters in 50 answers; `get_range` 287k |
| Answer length | 303 words (149–416) | Interpretation (part 3): 152 words |

By question type:

| Type | n | Cost | Model rounds | Tool rounds | Tool calls | Rewrites | Output tokens | Words |
|---|---|---|---|---|---|---|---|---|
| Direct lookup (dl) | 10 | $0.031 | 2.0 | 0.9 | 0.9 | 0 | 550 | 202 |
| Topic (tp) | 15 | $0.050 | 2.4 | 1.33 | 2.5 | 0.13 | 1,070 | 332 |
| Life situation (ls) | 15 | $0.064 | 2.8 | 1.8 | 4.2 | 0.6 | 1,295 | 347 |
| Speaker/chapter (sc) | 5 | $0.033 | 2.0 | 1.0 | 1.4 | 0 | 696 | 243 |
| Not addressed (na) | 5 | $0.079 | 3.2 | 2.0 | 4.8 | 1.2 | 1,593 | 342 |

## Where the money goes (ranked)

The lines add up to the $0.0515 mean.

| # | Driver | $ per answer | Share | In production (API) |
|---|---|---|---|---|
| 1 | Final answer output: visible text (~730 tokens) | $0.0146 | 28.3% | Same tokens; larger share (~38% of $0.038) |
| 2 | Tool results written to the cache (~2,900 tokens; 87% `get_range`) | $0.0145 | 28.1% | Same (the SDK uses the same lean results) |
| 3 | First-round prompt write (system prompt + question) | $0.0087 | 17.0% | ~12 points of this are the CLI re-writing ~1,700 tokens per call; the API writes ~200–700 |
| 4 | Final answer output: hidden thinking (~200 tokens, est.) | $0.0041 | 7.9% | Effort `medium` in both |
| 5 | Query-rewrite calls (0.34 per answer) | $0.0035 | 6.8% | ~$0.0019 (816 input + 110 output tokens, uncached) |
| 6 | Cache reads (prefix re-read every round) | $0.0029 | 5.6% | Similar |
| 7 | Validator retries (3 answers) | $0.0020 | 3.9% | Lower: the API continues the conversation; the CLI re-runs the whole agent |
| 8 | Direct-lookup calls, input side | $0.0009 | 1.7% | |
| 9 | Tool-call turns' output (~17 tokens per answer) | $0.0003 | 0.7% | |

## Where the time goes

| Proxy (mean per answer) | Value | Seconds in the SDK regression | Share of the SDK's 12.5 s |
|---|---|---|---|
| Output tokens | 1,049 | ~10.5 s per 1,000 | **~85%** |
| Extra tool rounds | 1.42 | 0.6–2.3 s each | ~5–25% (collinear with output) |
| Rewrite calls | 0.34 | ~1.5 s each | ~4% (up to ~3 s on ls/na answers) |
| Validator retry | 0.06 | a second generation | rare, doubles that answer's time |
| Tool execution (SQLite + local embeddings) | 2.8 calls | not separable; small | |

Output tokens explain the time almost on their own (R² 0.86–0.91), so **anything that shortens what the model
writes is a speed change**. Fewer rounds help less, and rewriting matters only on the answers that search.

## The ideas: estimated saving and quality risk

$ = CLI-measured tokens at API prices. % of the $0.0515 CLI mean (proportional levers save roughly the same
share of the $0.038 SDK cost, a little more since the CLI artifact is gone). Seconds: real-API estimate per
answer, mean over all answers. Estimates overlap where they touch the same tokens (noted), so don't add them all up.

| Idea | Saving per answer | Faster by | Quality risk | Evidence / notes |
|---|---|---|---|---|
| **Shorter answers**: interpretation ~100 words instead of ~150 | $0.0025 (4.9%) | ~1.3 s | **Low for the scored metrics** (verses, grounding unchanged); some loss of depth for users | 152-word interpretation today; −50 words ≈ −125 output tokens |
| Shorter answers: interpretation ~50 words (the existing `short` setting as default) | $0.0049 (9.5%) | **~2.6 s** | Medium: answers read thinner; the profile option would lose its meaning | −246 output tokens |
| **Prefetch retrieval before the agent starts** | **−$0.0097 (cost goes up ~19%)** | Saves at most one round on 3/46 answers; adds a rewrite (~1.5 s) before the agent unless run in parallel | Low to medium (may anchor the agent on the top 10; retrieval recall@10 on life situations is 73%) | The agent searches in round 1 in only 14/46 answers, and only searches in 3; the rest start with `get_range`. Prefetch adds ~1,030 tokens + a rewrite to every agent answer |
| **Skip query rewriting inside agent searches** | $0.0035 (6.8%) in CLI; **$0.0019 (~5% of SDK)** in the API | ~0.5 s mean, ~1.5–3 s on ls/na | Low–medium. Replay of all 17 agent searches without rewriting: 63% top-k overlap; of 42 cited verses those searches surfaced, 7 would drop out of that search; no cited must-have lost (the 2 at risk were also read by `get_range`). The agent's own queries are already Besant-style English | Haiku as the rewriter (config C) saves the same $ (~$0.0018) **with no measured quality loss** and keeps the recall help on life situations; it doesn't remove the latency |
| **Leaner tool results**: don't repeat a passage's context sentence | $0.0029 (5.7%) | <0.2 s (input tokens are cheap in time) | Very low: the sentence is already in the conversation | 20% of tool-result text is a context sentence the agent was already sent |
| Leaner: don't re-send verses already sent in this answer | $0.0010 (2.0%) | ~0 | Very low (could return "already shown: 2.47") | 7% of tool-result text |
| Leaner: speaker/addressee/chapter once per range, not per verse | $0.0017 (3.4%) | ~0 | Very low; speaker changes inside a range must still be marked | 12% of tool-result text (est. 80% of those fields) |
| Leaner: narrower neighbour window (7.1 → 5 verses per `get_range`) | $0.0037 (7.2%) | ~0 | Medium: less context; speaker hand-offs at range edges | Prompt says "e.g. two verses either side"; the agent reads wider |
| **Fewer rounds / softer pre-answer checklist** (one read round fewer on answers that have 2+) | $0.0035 (6.8%; overlaps the window change) | 0.3–1.0 s | **Medium, unmeasured.** The neighbour rule guards speaker/context; the SDK recall misses were all neighbour confusions. Needs an A/B eval | 22/50 answers have 2+ tool rounds. Lower-risk version: ask for all neighbour reads in one parallel round |
| **Model routing**: Haiku for verse references (dl) | $0.0060 (11.7%; overlaps the next row) | Faster (Haiku) | Low for verses (recall 100% on Haiku too) **but** Haiku's shortcut answers lose the opening section 5/16 times (model-compare); needs a prompt/format fix first | model-compare B. The rule-based router exists (`direct.detect`) |
| Model routing: Haiku for topics (tp) | $0.0144 (28%) | Faster | **High**: recall 95.7% vs 100%; needs a classifier; B was 30% shorter and less structured | Eval mix (30% topics) is not traffic mix |
| Model routing: Haiku for speaker/chapter (sc) | $0.0032 (6.2%) | Faster | **High**: recall 80.9% vs 100% | |
| **Caching**: direct lookup shares the agent's cached prefix (send tools with `tool_choice: none`) | ≤ $0.013 per cold direct lookup; ≤ $0.0010 per answer (2%), ~0 at steady traffic | ~1 s on a cold lookup | None (unit tests change) | `VERIFICATION.md` "Later" list. Only the first direct lookup per 5-min idle window misses |
| Caching: 1-hour TTL on the static prefix (tools + core prompt, ~4,100 tokens) | A cold miss costs ~$0.020 and ~1–2 s; 1-h writes cost 2× input but survive 5–60 min gaps | Cold-start only | None | Pays off only if requests are often 5–60 min apart; check real traffic |
| Caching: query-rewrite prompt (~816 tokens) | ~0 | | | Below the minimum cacheable length; padding it would cost more |
| *Extra:* **wider direct-lookup detection** ("What does 2.47 say?", "Quote 3.35", "What does verse 12.13 say?") | **$0.0025 (4.9%)** | ~3 s on those questions (670 → 370 output tokens, 2–5 rounds → 1) | Low: the shortcut answers verse-only questions; dl recall is 100% both ways. Keep "What does Krishna say in 11.32?"-style questions in mind (still a pure reference) | 6/10 dl questions missed: `does`, `say`, `verse`… combinations fall outside `FILLER` / `_strip_refs` |
| *Extra:* lower effort on the final answer (less thinking) | ~$0.0020 (3.9%) if half the ~200 thinking tokens go | ~1 s | Unknown; `high` effort was tested and was dearer, not better. `low` is untested | Thinking is redacted in transcripts; the size is an estimate |

## Recommended order of changes

Each step should be measured with the same harness (`reports/cost-speed/run.sh` + `analyze.py`) and the
gate used before (0 grounding failures, not_addressed 5/5, recall within run-to-run noise, multilingual sets
ready).

1. **Widen direct-lookup detection.** ~5% cheaper, ~3 s faster on verse questions, low risk, small code change
   in `src/pipeline/direct.py` with tests. Makes later Haiku routing for verse lookups easier.
2. **Leaner `get_range` results**: no repeated context sentence, no re-sent verses, speaker/addressee once per
   range. ~11% cheaper together, very low risk. Touches `gita_search/lean.py` (used by both backends).
3. **Haiku for query rewriting** (config C, already measured: same quality). ~4% cheaper in production. Keep the
   rewriter; don't remove it, since the replay shows it does change what searches return.
4. **Decide the default answer length.** The biggest single lever for speed (~1.3–2.6 s of ~12.5 s) and worth
   5–10% of cost. It's a product decision, not a technical one; the scored metrics won't move.
5. **Eval a softer checklist and lower effort**, one at a time: "read neighbours in one parallel round" first,
   then a narrower window, then `effort: low` for the agent. Each could save 4–7% and up to ~1 s, but quality
   is unmeasured.
6. **Later / only with more work:** Haiku for verse lookups (after a formatting fix); a 1-hour cache TTL if
   traffic is sparse; the direct-lookup cache prefix.
7. **Don't:** prefetch retrieval (raises cost), and routing topic or speaker questions to Haiku (recall drops).

Steps 1–3 together: roughly 20% off the cost per answer with low quality risk; with step 4 (100-word
interpretation), ~25% and ~1.5–2 s faster.

## What a real latency check would need

- The **API backend** (`GITA_AGENT_BACKEND=api`) with a key, run from the production region/host (or the
  production stack itself), not the CLI: the CLI adds process start-up, its own prompt and 1-hour cache writes.
- **Client-side timings per answer**: time to first `status`, time to first text (today ≈ total, because text is
  released only after validation), and time to `done`; p50 / p90 / max, not just means.
- **Server-side timings per step**: each Messages API request (time to first token and total), each rewrite
  call, each tool execution (search, embedding), validation and rendering. Today only the per-answer total is
  logged; per-request durations would need a small logging hook like `reports/sdk/calllog.py`.
- **Realistic traffic**: concurrency and spacing like production, both warm and cold cache (the first request
  after 5 idle minutes pays the prefix write and ~1–2 s more), and a few repeats (n ≥ 50 × 3) because single
  runs vary.
- **The multilingual mix**: Indian-language answers average ~1,900–2,000 output tokens vs ~1,050 in English, so
  they take roughly twice as long and the answer-length lever matters more there.

## Per-answer breakdown

Model rounds = model requests (tool rounds + the answer turn; retries included). Output (final turn) = output
tokens of the answer-writing turn, including thinking. Cost at API prices with 5-minute cache writes.

<details>
<summary>All 50 answers</summary>

| Q | Path | Model rounds | Tool rounds | Tool calls (read / search) | Rewrites | Retries | Input | Output (final turn) | Cache read | Cache write | Words | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dl-01 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 492 (468) | 6,337 | 7,052 | 220 | $0.0464 |
| dl-02 | direct | 1 | 0 | 0 (0 / 0) | 0 | 0 | 2 | 371 (371) | 0 | 3,999 | 191 | $0.0274 |
| dl-03 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 604 (580) | 6,345 | 7,228 | 253 | $0.0495 |
| dl-04 | direct | 1 | 0 | 0 (0 / 0) | 0 | 0 | 2 | 371 (371) | 2,475 | 1,525 | 197 | $0.0155 |
| dl-05 | agent | 5 | 3 | 3 (3 / 0) | 0 | 1 | 10 | 1,063 (437) | 29,773 | 6,092 | 183 | $0.0577 |
| dl-06 | direct | 1 | 0 | 0 (0 / 0) | 0 | 0 | 2 | 347 (347) | 2,475 | 1,530 | 185 | $0.0151 |
| dl-07 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 377 (353) | 10,993 | 2,399 | 149 | $0.0217 |
| dl-08 | agent | 3 | 2 | 2 (1 / 0) | 0 | 0 | 6 | 914 (885) | 18,239 | 3,069 | 192 | $0.0373 |
| dl-09 | direct | 1 | 0 | 0 (0 / 0) | 0 | 0 | 2 | 387 (387) | 2,475 | 1,610 | 202 | $0.0163 |
| dl-10 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 573 (549) | 10,993 | 2,407 | 249 | $0.0257 |
| tp-01 | agent | 3 | 2 | 5 (4 / 1) | 1 | 0 | 8 | 1,299 (1,116) | 21,705 | 9,691 | 317 | $0.0788 |
| tp-02 | agent | 4 | 2 | 4 (3 / 1) | 1 | 1 | 10 | 2,630 (1,259) | 25,218 | 9,619 | 403 | $0.1058 |
| tp-03 | agent | 3 | 2 | 3 (3 / 0) | 0 | 0 | 6 | 1,118 (1,085) | 19,951 | 5,895 | 416 | $0.0558 |
| tp-04 | agent | 3 | 2 | 2 (2 / 0) | 0 | 0 | 6 | 956 (943) | 19,363 | 4,388 | 343 | $0.0450 |
| tp-05 | agent | 2 | 1 | 2 (2 / 0) | 0 | 0 | 4 | 1,040 (1,039) | 10,999 | 5,359 | 382 | $0.0498 |
| tp-06 | agent | 2 | 1 | 2 (2 / 0) | 0 | 0 | 4 | 806 (798) | 11,000 | 3,361 | 246 | $0.0351 |
| tp-07 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 897 (890) | 10,995 | 3,021 | 358 | $0.0353 |
| tp-08 | agent | 2 | 1 | 2 (2 / 0) | 0 | 0 | 4 | 1,034 (1,027) | 10,993 | 4,741 | 375 | $0.0466 |
| tp-09 | agent | 2 | 1 | 4 (4 / 0) | 0 | 0 | 4 | 982 (954) | 11,002 | 5,313 | 306 | $0.0484 |
| tp-10 | agent | 2 | 1 | 3 (3 / 0) | 0 | 0 | 4 | 1,018 (1,009) | 11,001 | 4,909 | 312 | $0.0471 |
| tp-11 | agent | 3 | 2 | 5 (5 / 0) | 0 | 0 | 6 | 1,209 (1,193) | 20,416 | 5,441 | 295 | $0.0555 |
| tp-12 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 628 (600) | 10,995 | 2,823 | 265 | $0.0289 |
| tp-13 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 964 (940) | 11,007 | 4,336 | 393 | $0.0432 |
| tp-14 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 855 (847) | 10,995 | 4,817 | 334 | $0.0434 |
| tp-15 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 620 (618) | 10,998 | 2,670 | 240 | $0.0280 |
| ls-01 | agent | 3 | 2 | 4 (3 / 1) | 1 | 0 | 8 | 1,272 (1,109) | 20,350 | 6,519 | 358 | $0.0621 |
| ls-02 | agent | 3 | 2 | 3 (2 / 1) | 1 | 0 | 8 | 1,379 (1,224) | 22,202 | 7,875 | 402 | $0.0714 |
| ls-03 | agent | 2 | 1 | 4 (4 / 0) | 0 | 0 | 4 | 1,252 (1,249) | 11,014 | 5,355 | 370 | $0.0540 |
| ls-04 | agent | 3 | 2 | 5 (3 / 2) | 2 | 0 | 10 | 1,410 (1,071) | 21,040 | 7,798 | 281 | $0.0714 |
| ls-05 | agent | 3 | 2 | 5 (4 / 1) | 1 | 0 | 8 | 1,316 (1,173) | 22,102 | 7,595 | 275 | $0.0687 |
| ls-06 | agent | 3 | 2 | 2 (2 / 0) | 0 | 0 | 6 | 866 (853) | 19,142 | 4,407 | 256 | $0.0432 |
| ls-07 | agent | 2 | 1 | 5 (5 / 0) | 0 | 0 | 4 | 1,383 (1,375) | 11,001 | 5,745 | 384 | $0.0586 |
| ls-08 | agent | 3 | 2 | 4 (4 / 0) | 0 | 0 | 6 | 1,329 (1,323) | 20,934 | 6,041 | 396 | $0.0610 |
| ls-09 | agent | 3 | 2 | 4 (3 / 1) | 1 | 0 | 8 | 1,199 (1,058) | 20,586 | 5,895 | 318 | $0.0576 |
| ls-10 | agent | 4 | 3 | 7 (5 / 2) | 2 | 0 | 12 | 1,799 (1,465) | 36,023 | 12,863 | 370 | $0.1075 |
| ls-11 | agent | 3 | 2 | 5 (5 / 0) | 0 | 0 | 6 | 1,482 (1,470) | 21,867 | 7,633 | 385 | $0.0722 |
| ls-12 | agent | 2 | 1 | 4 (4 / 0) | 0 | 0 | 4 | 1,097 (1,094) | 11,007 | 4,760 | 327 | $0.0480 |
| ls-13 | agent | 2 | 1 | 2 (2 / 0) | 0 | 0 | 4 | 956 (947) | 11,011 | 5,319 | 372 | $0.0479 |
| ls-14 | agent | 3 | 2 | 4 (3 / 1) | 1 | 0 | 8 | 1,326 (1,176) | 22,352 | 7,914 | 347 | $0.0706 |
| ls-15 | agent | 3 | 2 | 5 (4 / 1) | 0 | 0 | 6 | 1,364 (1,353) | 19,942 | 6,099 | 365 | $0.0618 |
| sc-01 | agent | 2 | 1 | 2 (2 / 0) | 0 | 0 | 4 | 727 (719) | 10,997 | 3,473 | 226 | $0.0341 |
| sc-02 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 791 (785) | 11,003 | 4,215 | 281 | $0.0391 |
| sc-03 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 766 (741) | 11,004 | 3,600 | 286 | $0.0355 |
| sc-04 | agent | 2 | 1 | 2 (1 / 1) | 0 | 0 | 4 | 567 (543) | 11,004 | 2,528 | 177 | $0.0262 |
| sc-05 | agent | 2 | 1 | 1 (1 / 0) | 0 | 0 | 4 | 627 (603) | 11,003 | 3,101 | 247 | $0.0303 |
| na-01 | agent | 4 | 2 | 5 (3 / 2) | 2 | 1 | 12 | 2,220 (1,166) | 26,712 | 11,233 | 306 | $0.1060 |
| na-02 | agent | 3 | 2 | 4 (3 / 1) | 1 | 0 | 8 | 1,390 (1,224) | 20,396 | 6,851 | 400 | $0.0662 |
| na-03 | agent | 3 | 2 | 5 (5 / 0) | 0 | 0 | 6 | 1,451 (1,440) | 22,136 | 7,159 | 414 | $0.0693 |
| na-04 | agent | 2 | 1 | 3 (3 / 0) | 0 | 0 | 4 | 1,037 (1,029) | 11,000 | 5,787 | 288 | $0.0519 |
| na-05 | agent | 4 | 3 | 7 (3 / 4) | 3 | 0 | 14 | 1,869 (1,347) | 33,976 | 11,112 | 304 | $0.0998 |

</details>

## Files

- `reports/cost-speed/run.sh`, `bin/claude`: the profiling run and logging wrapper (eval only).
- `reports/cost-speed/calls/A1.jsonl`, `transcripts/A1/`: every model call and its raw output.
- `reports/cost-speed/analyze.py` → `profile-A1.json`; `offline.py` → `offline-A1.json`;
  `levers.py` → `levers-A1.json`; `table.py` → the table above.
- `eval/results/cost-speed-2026-11-02/run-A1.json`, `eval/scores/cost-speed-2026-11-02/scores-A1.json`.

Reproduce the analysis (no model calls; the answer key comes from `origin/eval-key`):

```bash
git show origin/eval-key:eval/answer_key.json > /tmp/answer_key.json
```

```bash
python3 reports/cost-speed/analyze.py --run eval/results/cost-speed-2026-11-02/run-A1.json --calls reports/cost-speed/calls/A1.jsonl --out reports/cost-speed/profile-A1.json
```

```bash
python3 reports/cost-speed/offline.py --profile reports/cost-speed/profile-A1.json --calls reports/cost-speed/calls/A1.jsonl --key /tmp/answer_key.json --out reports/cost-speed/offline-A1.json
```

```bash
python3 reports/cost-speed/levers.py > reports/cost-speed/levers-A1.json
```
