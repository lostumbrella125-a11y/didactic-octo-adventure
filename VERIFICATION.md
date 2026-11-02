# Verification

Gita chatbot MVP (native Android app + self-hosted backend), branch `claude/peaceful-johnson-gdbxm6`.
Contract: [`docs/CONTRACT.md`](docs/CONTRACT.md) (1.1). Date: 2026-11-01; SDK backend runs against the real API: 2026-11-02.

## Summary

| | |
|---|---|
| Independent review | 2 rounds. Round 1: 76 PASS, 1 FAIL, 4 unverifiable, 4 pending. The FAIL (a missing API key used up a user's daily question) was fixed in `db94885`. Round 2 at `db94885`: **77 PASS, 0 FAIL, 4 FAIL-UNVERIFIABLE**, and 3 pending items that this file and the PR complete. |
| Python tests | `python3 -m pytest -q`: 539 passed (4 live tests deselected; includes 24 tests in `tests/eval_ml/test_ml_sanskrit_still_flagged.py` showing that real Sanskrit in Devanagari and IAST, from all 700 verses, is still flagged in Hindi/Marathi answers, also when it sits next to the Hindi phrase the loosening reclassifies, and 12 `NA_RE` tests in `tests/test_score.py`) · `PYTHONPATH=src:server python3 -m pytest server/tests -q`: 66 passed · `android/mock-server`: 20 passed |
| Lint / types | ruff clean on every file this work added or changed; mypy clean for `src/pipeline` and `server/gita_server` |
| Android | `./gradlew assembleDebug lintDebug testDebugUnitTest bundleRelease`: BUILD SUCCESSFUL; 115 unit tests (72 of them screenshots); signed AAB verifies (`jar verified`) |
| Deployment | `deploy/test/verify.sh --real`: 31 passed, 0 failed (reviewer, fresh build of `db94885`) |
| Live tests, SDK | `ANTHROPIC_API_KEY=… GITA_AGENT_BACKEND=api python3 -m pytest -m live tests/pipeline/test_live.py -s`: **4 passed** (135 s), every answer `backend: api` (`reports/sdk/live-answers.jsonl`) |
| E2E, real model | SDK backend, local server: **12/12** (`e2e/results/e2e-sdk-local.json`). CLI backend, earlier run: 12/12 (`e2e/results/e2e-run.json`) |
| E2E, Docker stack | SDK backend, real pipeline through Caddy (`http://127.0.0.1`): **12/12** (`e2e/results/e2e-docker-sdk.json`). Fake pipeline: 12/12 (`e2e/results/e2e-docker-fake.json`). See open issue 2 |
| English eval | CLI backend: passes every bar. SDK backend (3 runs, re-scored after the `NA_RE` fix): grounding failures 0, typo mentions 0, not_addressed 5/5 in every run. Must-have recall 94.4% / 95.6% / 95.6% (CLI: 96.7%): **accepted, within run-to-run variance** (open issue 1) |
| Multilingual eval | All 9 sets ready (hi, Hinglish, ta, te, kn, ml, mr, bn, gu), with the CLI backend and with the SDK backend |
| Prompt caching, SDK | `cache_read_input_tokens` > 0 on every agent model call after the first, except the first direct lookup of a session (live: 22/22 calls after the first; evals: 872/872, cache already warm; E2E: 19/20). Open issue 1 has the per-request numbers |

**Most important caveat.** The production `api` backend (Anthropic SDK, `src/pipeline/api_backend.py`) has
now answered against the real API: live tests, E2E locally and through Docker, and both evals. It is
grounded (0 grounding failures in 330 eval answers) and works in all 9 languages, and it is faster and
cheaper than the CLI backend. English must-have recall is slightly lower: 94.4%, 95.6% and 95.6% in three SDK
runs, against 96.7% for the CLI run (CLI runs on 2026-11-01: 96.7–97.8%). That is one or two must-have
verses out of 45 questions; each time the model cited a neighbouring verse instead (ls-11: 2.33 instead of
2.31; ls-10: 16.13–15 instead of 16.4). Both backends get the same tools, lean results and query rewriting,
and raising the effort to `high` did not close the gap. **This gap is accepted as within run-to-run
variance** (decision 2026-11-02). The run-1 not_addressed miss (na-04, "The Gita has no advice on parenting or on
teenagers") was a scorer misreading: `NA_RE` now accepts "has/offers/gives no advice/guidance/…" (with tests
that an answer that does address the question still fails). After re-scoring, not_addressed is 5/5 in all
three runs. The CLI run re-scored with the new scorer is unchanged (96.7%, 5/5). Details are in open issue 1.

## English eval through the API (50 questions) vs the last run (r3)

Results: `eval/results/run-api-2026-11-01/run-api-en.json`. Scores: `eval/scores/scores-api-2026-11-01.json`.
r3: `eval/scores/scores-2026-11-01-r3.json`. Both were scored with the same `eval/score.py` and
the hidden answer key (`origin/eval-key`). Run A (raw retrieval) is copied from r3, because the API
doesn't expose it.

| Metric | r3 (agent via CLI, direct) | API run (agent via CLI backend behind the HTTP API) | Bar |
|---|---|---|---|
| Grounding failures | 4 | **0** | 0 |
| Must-have recall | 96.7% | **96.7%** | ≥ 95% |
| not_addressed | 5/5 | **5/5** | 5/5 |
| Answers mentioning typos / stored text | 0 | **0** | 0 |
| Citation precision | 81.4% | 83.2% | |
| Mean time per answer | 20.6 s | 18.8 s | |
| Mean cost per answer | $0.138 | $0.067 | |
| Mean tokens per answer | 34.2k | 22.2k | |
| Mean tool calls per answer | 3.28 | 2.88 | |
| Errors | 0/50 | 0/50 | |

Lower cost and fewer tokens come from the lean tool results (id, translation, speaker, chapter,
context only) and fewer tool calls. Cost is what the CLI reports. The SDK backend's measured numbers
are in "CLI backend vs SDK backend" below. Time to first SSE status event was 0.01–0.03 s (E2E `first_status_s`).

## Multilingual eval (20 questions × 9 language sets)

Results: `eval/results/run-api-2026-11-01/ml/`. Scores: `eval/scores/ml/scores-ml-2026-11-01.{json,md}`.
Pass bar per language: grounding failures 0, every answer in the correct language, recall within
10 points of English on the same 20 ids.

| Language | Status | Answers | Errors | Correct language | Grounding failures (score.py / cards / script) | Recall | vs English | Avg time | Avg cost |
|---|---|---|---|---|---|---|---|---|---|
| hi | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | +0.0 pts | 20.9 s | $0.068 |
| hi-Latn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | +0.0 pts | 28.6 s | $0.073 |
| ta | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | +0.0 pts | 27.6 s | $0.078 |
| te | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | +0.0 pts | 24.3 s | $0.076 |
| kn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | +0.0 pts | 31.5 s | $0.103 |
| ml | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | +0.0 pts | 27.3 s | $0.086 |
| mr | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 97.2% | +2.8 pts | 23.3 s | $0.074 |
| bn | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | +0.0 pts | 41.9 s | $0.159 |
| gu | ready | 20 | 0 | 20/20 | 0 (0 / 0 / 0) | 94.4% | +0.0 pts | 22.9 s | $0.075 |

**Ready: all 9 sets. Not ready: none.**

The first scoring marked hi and mr **not ready**. Both cases were scorer misreadings of correct
answers, so I fixed the scorer, added regression tests built from the real answers, and left the
pass bar unchanged (`aaeb145`):
- **mr tp-13.** Two short meaning lines were detected as Hindi, because the detector counted जो/तो as
  Hindi-only words, though "जो … तो" is ordinary Marathi too. The rest of the answer scored mr 26 : hi 6.
- **hi sc-01.** `eval/score.py` treats any Devanagari span as quoted Sanskrit, and flagged the Hindi
  phrase "ज्ञान का और कर्म का" ("of knowledge and of action") as a misquote of 18.18. In hi/mr answers a
  flagged span is now reclassified as prose only if **both** of these find no verse text: no two
  consecutive words occur in any stored Sanskrit verse, and the validator's Sanskrit n-gram index
  finds nothing. This was the only reclassified span. It is listed under `reclassified_as_prose` in
  the score JSON, for a human to check.

`eval/score.py`'s not_addressed check is an English regex, so it is reported for other languages but
not counted in the pass bar.

## CLI backend vs SDK backend (2026-11-02)

The same 50 English questions and 20 × 9 translated questions, through the HTTP API, scored with the same
`eval/score.py` / `score_ml.py` and the hidden key. CLI numbers come from the existing files
(`eval/results/run-api-2026-11-01/`, `eval/scores/scores-api-2026-11-01.json`,
`eval/scores/ml/scores-ml-2026-11-01.json`). SDK files: `eval/results/run-sdk-2026-11-02/`,
`eval/scores/scores-sdk-2026-11-02{,-medium-2,-high}.json`, `eval/scores/ml/scores-ml-sdk-2026-11-02.{json,md}`.
SDK run 1 is the production configuration (`GITA_AGENT_EFFORT=medium`) and is the SDK run of record. Runs 2
and 3 are fix attempts (open issue 1). Same model in every run: `claude-opus-5-5`. Time is client-measured until
`done`. Tokens are per answer, summed over its model calls (agent and query rewriting): input / output /
cache read / cache creation.

| | CLI (2026-11-01) | **SDK run 1** (medium) | SDK run 2 (medium) | SDK run 3 (high) | Bar |
|---|---|---|---|---|---|
| **English, 50 questions** | | | | | |
| Grounding failures | 0 | **0** | 0 | 0 | 0 |
| Must-have recall | 96.7% | **94.4%** † | 95.6% † | 95.6% † | ≥ CLI (96.7%) |
| not_addressed (re-scored after the `NA_RE` fix) | 5/5 | **5/5** | 5/5 | 5/5 | 5/5 |
| Typo / stored-text mentions | 0 | **0** | 0 | 0 | 0 |
| Citation precision | 83.2% | 85.4% | 83.3% | 82.7% | |
| Mean / worst time per answer | 18.8 s / 39.4 s | **12.5 s / 25.2 s** | 12.7 s / 26.7 s | 15.3 s / 36.6 s | |
| Mean / worst cost per answer | $0.067 / $0.143 (re-priced: $0.051 / $0.107) | **$0.038 / $0.082** | $0.037 / $0.072 | $0.048 / $0.129 | |
| Mean tokens per answer | 6 / 1,055 / 15,793 / 5,330 | **193 / 1,003 / 12,165 / 2,980** | 225 / 1,033 / 12,485 / 2,628 | 496 / 1,207 / 15,508 / 3,691 | |
| Total tokens, 50 answers | 284 / 52,769 / 789,670 / 266,512 | **9,632 / 50,145 / 608,256 / 148,992** | 11,236 / 51,645 / 624,238 / 131,379 | 24,776 / 60,338 / 775,392 / 184,554 | |
| Errors | 0/50 | 0/50 | 0/50 | 0/50 | |
| **Multilingual, 20 × 9 = 180** | | | | | |
| Grounding failures | 0 | **0** | | | 0 |
| Language sets ready | 9/9 | **9/9** | | | 9/9 |
| Recall range across sets (same 20 ids) | 94.4–97.2% | 91.7–97.2% | | | within 10 pts of English |
| Mean / worst time per answer | 27.6 s / 51.1 s | **21.3 s / 46.4 s** | | | |
| Mean / worst cost per answer | $0.088 / $0.197 (re-priced: $0.071 / $0.155) | **$0.060 / $0.144** | | | |
| Mean tokens per answer | 6 / 1,924 / 15,288 / 5,813 | **312 / 1,975 / 13,033 / 3,396** | | | |
| Total tokens, 180 answers | 1,002 / 346,334 / 2,751,895 / 1,046,313 | **56,104 / 355,443 / 2,346,013 / 611,248** | | | |

Cost: the CLI column is what the CLI reported. The CLI writes its cache with the 1-hour TTL, billed at 2 × input,
so its cache creation costs more than the SDK's 5-minute writes. "Re-priced" puts the CLI's tokens through
`src/pipeline/usage.py`, the same price table the SDK numbers use (1.25 × input for cache writes), so the
two columns can be compared directly. The SDK's higher uncached input comes from the query-rewrite calls
(~860 tokens each, too short to cache) and the uncached per-request system block. With the CLI, both of
these sit inside its cached prompt. With the SDK, answers took 34% less time on average in English and 23%
less in the multilingual set. Re-priced, they cost 25% less in English and 15% less in the multilingual
set. English recall is 1–2 must-have verses lower in every SDK run.

† Below the bar by 1–2 must-have verses out of 45. Accepted as within run-to-run variance (decision 2026-11-02; the CLI backend itself scored 96.7–97.8% across its runs). The bar is unchanged.

## Open issues

1. **Anthropic SDK backend against the real API: run 2026-11-02. Works; the 1–2 verse English recall gap is accepted as within run-to-run variance.**
   Key passed per command as `ANTHROPIC_API_KEY="$GITA_ANTHROPIC_API_KEY"` and never written to the repo.
   Per-call usage was logged by wrapping `pipeline.usage.Usage.add` (`reports/sdk/calllog.py`, server started with
   `reports/sdk/serve.py`), so no product code changed. The logs are `reports/sdk/*-calls.jsonl`, summarised in
   `reports/sdk/summary.json` (`python3 reports/sdk/summarize.py`).
   - **Live tests:** `GITA_AGENT_BACKEND=api python3 -m pytest -m live tests/pipeline/test_live.py -s` gave
     **4 passed** in 135.7 s (8 answers, `reports/sdk/live-answers.jsonl`), every one `backend: api`, none redacted.
   - **E2E, local server** (`GITA_AGENT_BACKEND=api`, `RATE_LIMIT_PER_DAY=8`): **12/12** (`e2e/results/e2e-sdk-local.json`).
   - **Stream and request shape:** the real API accepted `betas=[server-side-fallback-2026-07-01]`, `fallbacks="default"`,
     `output_config.effort`, top-level `cache_control` and the system/tool cache breakpoints on every request
     (over 1,000 logged model calls across the live tests, local E2E and evals, 0 API errors). No fallback was triggered (all 330 eval answers were served by
     `claude-opus-5-5`). The forced final round (`tool_choice: none` after 8 tool rounds) never came up in real
     runs. The most rounds any answer used was 5, so that path is still covered only by unit tests.
     Validation retries: 32/330 answers took 2 attempts (CLI: 24/230). 0 redactions.
   - **English eval:** grounding failures 0, typo mentions 0 and not_addressed 5/5 in all three runs. Must-have recall
     was 94.4% / 95.6% / 95.6% against the CLI's 96.7% (comparison table below). Fix attempts (3 of 5): (1) a
     second full run with the same settings, to measure variance: 95.6%; (2) a full run with `GITA_AGENT_EFFORT=high`
     (the CLI backend passes no effort flag, so it runs at the CLI's default): 95.6%, slower and dearer;
     (3) a check that both backends see the same thing: same `gita_search.lean` results, same tool definitions,
     query rewriting active (87 rewrite calls). Missed must-haves, SDK: ls-02 2.11, ls-03 3.8, ls-10 16.4, ls-11 2.31,
     ls-13 2.27 (run 1); CLI run: ls-02 2.11, ls-03 3.8, ls-13 2.27. In each SDK miss the model cited a neighbouring verse
     (ls-11: 2.33 and 2.38; ls-10: 16.13–15 and 13.7–8). I stopped there. The remaining levers are prompt edits aimed at
     specific answer-key verses, which would be fitting the prompt to the test set. **Decision (2026-11-02): the gap
     is accepted as within run-to-run variance.** The recall bar itself is unchanged. not_addressed was first
     scored 4/5 in run 1: na-04 opens "The Gita has no advice on parenting or on teenagers", which `NA_RE` didn't
     match. Per the decision, `eval/score.py`'s `NA_RE` now also accepts "has/have/offers/gives/provides/contains no
     [one word] advice/guidance/teaching/instructions/rules/techniques/recommendations/answer", but not "no
     shortage/lack/end/limit/doubt of …". Tests in `tests/test_score.py`: 7 such phrasings pass, and 5 answers that do
     address the question (including "has no shortage of advice") still fail. All SDK English runs were re-scored with
     no new API calls: 5/5 each, recall and grounding unchanged. The CLI run re-scored with the same scorer is
     unchanged (96.7%, 5/5).
   - **Multilingual eval:** all 9 sets **ready** (`eval/scores/ml/scores-ml-sdk-2026-11-02.md`), compared against the SDK
     English run.
   - **Prompt caching: works; one cold miss per session on the first direct lookup.** Every agent call after the
     first in a session read from the cache: live 22/22, evals 872/872 (cache already warm from the E2E run),
     E2E 19/20. The exception is the first direct lookup ("2.47") in both E2E runs: `cache_read` 0,
     `cache_creation` 2,709. The direct-lookup call sends no tools, so the cached tools + core-prompt prefix isn't a
     prefix of it. The next direct lookup (18.66) read 2,315 from its own cache entry. The 87 query-rewrite calls
     never read the cache, because their prompt (~860 input tokens) is below the minimum cacheable length.
     A possible fix is in the "Later" list below.

   Live tests, per model call (one row = one Messages API request, in order):

   | Call | Input | Output | Cache read | Cache creation |
   |---|---|---|---|---|
   | 1 | 4 | 267 | 0 | 4362 |
   | 2 | 2 | 453 | 4362 | 1543 |
   | 3 | 2 | 91 | 5905 | 3411 |
   | 4 | 2 | 684 | 9316 | 883 |
   | 5 | 4 | 247 | 4362 | 675 |
   | 6 | 2 | 179 | 5037 | 2449 |
   | 7 | 2 | 738 | 7486 | 2455 |
   | 8 | 4 | 321 | 4127 | 307 |
   | 9 | 2 | 91 | 4434 | 2448 |
   | 10 | 2 | 1101 | 6882 | 890 |
   | 11 | 4 | 249 | 4434 | 1091 |
   | 12 | 2 | 1207 | 5525 | 1554 |
   | 13 | 4 | 230 | 4127 | 223 |
   | 14 | 2 | 465 | 4350 | 1632 |
   | 15 | 4 | 194 | 4350 | 476 |
   | 16 | 2 | 91 | 4826 | 243 |
   | 17 | 2 | 550 | 5069 | 807 |
   | 18 | 4 | 179 | 4127 | 244 |
   | 19 | 2 | 361 | 4371 | 1111 |
   | 20 | 4 | 255 | 4127 | 254 |
   | 21 | 2 | 179 | 4381 | 2115 |
   | 22 | 2 | 145 | 6496 | 1720 |
   | 23 | 2 | 1070 | 8216 | 648 |

   E2E, local server, per answer (`reports/sdk/e2e-local-answer-logs.json`; tokens are summed over the answer's model calls):

   | # | Language | Time | Cost | Input | Output | Cache read | Cache creation |
   |---|---|---|---|---|---|---|---|
   | 1 | en | 23.3 s | $0.059 | 826 | 1391 | 21880 | 4602 |
   | 2 | hi | 10.6 s | $0.030 | 6 | 1017 | 8550 | 1648 |
   | 3 | ta | 25.7 s | $0.069 | 10 | 2055 | 23686 | 4629 |
   | 4 | en (direct lookup) | 4.4 s | $0.019 | 4 | 269 | 0 | 2709 |
   | 5 | en | 23.6 s | $0.074 | 2518 | 1650 | 15198 | 5659 |
   | 6 | en | 15.3 s | $0.049 | 8 | 1310 | 16997 | 3947 |
   | 7 | ml | 20.7 s | $0.073 | 839 | 2059 | 16364 | 5029 |
   | 8 | ml (direct lookup) | 7.3 s | $0.018 | 4 | 726 | 2315 | 503 |

   E2E through Docker, per answer (`reports/sdk/e2e-docker-answer-logs.json`):

   | # | Language | Time | Cost | Input | Output | Cache read | Cache creation |
   |---|---|---|---|---|---|---|---|
   | 1 | en | 19.6 s | $0.078 | 826 | 1337 | 17895 | 8946 |
   | 2 | hi | 16.5 s | $0.053 | 872 | 1503 | 14659 | 3343 |
   | 3 | ta | 24.2 s | $0.059 | 8 | 1893 | 15551 | 3605 |
   | 4 | en (direct lookup) | 4.8 s | $0.020 | 4 | 300 | 0 | 2709 |
   | 5 | en | 21.6 s | $0.077 | 2511 | 1738 | 15189 | 5762 |
   | 6 | en | 19.0 s | $0.059 | 10 | 1837 | 16522 | 3690 |
   | 7 | ml | 20.2 s | $0.076 | 840 | 2159 | 16617 | 5282 |
   | 8 | ml (direct lookup) | 7.6 s | $0.019 | 4 | 814 | 2315 | 503 |

   History: on 2026-11-01 a follow-up session had no key, and the same live test gave 4 failed
   (`TypeError: Could not resolve authentication method`, 0 model calls).
2. **Real-model answers through the Docker stack: 12/12 (2026-11-02).** `.env` from `.env.example`, with the key and
   `RATE_LIMIT_PER_DAY=8` (`.env` is git-ignored and was never staged). Images built through the proxy override as
   `verify.sh` does. Then `./deploy/local-up.sh --no-build`, and `e2e/run_e2e.py --base-url http://127.0.0.1
   --users-db <host path of the gita_users_data volume, opened read-only>`: **12/12** (`e2e/results/e2e-docker-sdk.json`).
   The first try failed 4/12 with `APIConnectionError` (`reports/sdk/e2e-docker-sdk-attempt1-tls.json`). This
   sandbox intercepts outbound TLS, and the image doesn't trust the sandbox CA. That's an artifact of the
   sandbox, not a product bug: on a normal host the image's CA bundle verifies api.anthropic.com. For the run, a
   compose override that wasn't committed mounted `/root/.ccr/ca-bundle.crt` into the backend and set
   `SSL_CERT_FILE`, through `COMPOSE_FILE=docker-compose.yml:<override>`. The Docker answers matched the local
   ones in shape and cost (table above).
3. **App not run on a device or emulator (FAIL-UNVERIFIABLE).** There is no KVM here. What was checked instead:
   Robolectric unit, ViewModel and screenshot tests, and the Android `ContractTest` against the real
   local backend (`-PcontractBaseUrl`): full flow and 429 passed, and the mock-only SSE error-hook test
   doesn't apply. Microphone (SpeechRecognizer), read aloud (TextToSpeech), permission prompts, the
   minified release build and the Android 8–9 font path still need a device.
4. **Startup time and scrolling smoothness not measured (FAIL-UNVERIFIABLE).** Needs a device.
5. **Translations need native-speaker review**: app UI strings (9 languages), the translated answer headings and
   redaction note (`src/pipeline/languages.py`), and the eval question translations. All were written
   by the model. No verse text was translated.
6. **Verse 3.20 "he world": fixed from the source (2026-11-01).** The Besant snapshot listed in SOURCES.md
   (`sources/raw/besant/discourse_03.json`) carries Wikisource's proofreader note `[sic] 'the'` on the printed
   "he". Internet Archive's OCR of the same scan reads "be world", so the print has a damaged letter.
   Corrected to "welfare of the world" as a `print_misprint_sic` entry in `data/corrections.json`. Rebuilt
   with `scripts/build.py` plus `python -m gita_search.index`; `scripts/validate.py` passes. Logged in
   `data/FIXES.md`. The other English [sic] notes were not reviewed. Re-checked 2026-11-02: `data/gita.json` and `data/gita.sqlite` both read "welfare of
   the world", and `scripts/validate.py` passes.
7. **Smaller known limits:**
   - In a range placeholder `{{verse:A-B}}` only the last card carries the meaning line (CONTRACT §6).
   - The conversation list shows the first 50 (no "load more" in the app yet).
   - A stream in progress is cut when the backend is updated (`stop_grace_period` 30 s; answers can take up to 120 s; documented in DEPLOY.md).
   - A pipeline thread that is stuck after a timeout keeps running until it returns.
   - Building the Docker image inside this sandbox needs the proxy CA (handled by `verify.sh`).
   - `ruff check .` shows 17 errors in files that predate this work (`eval/score.py`, `eval/validate.py`, `scripts/`).
   - The server and root pytest suites run as two commands (their `conftest` helpers would clash in one process).
   - `FakePipeline`'s meaning lines are English, so the Android contract test can't target a fake-backed server.

## Later

- **Direct-lookup cache prefix.** Send the tools with `tool_choice: none` on direct-lookup calls too, so they share the agent's
  cached tools + core-prompt prefix and the first direct lookup of a session reads the cache (today: 0 read, 2,709
  created; see open issue 1). This changes the direct-lookup request, so the unit tests for it would need updating.

## How each check was run

| Check | Command |
|---|---|
| Python tests | `python3 -m pytest -q` and `PYTHONPATH=src:server python3 -m pytest server/tests -q` |
| Lint / types | `ruff check src tests server e2e eval/multilingual eval/api_run.py docs/schemas android/mock-server`; `mypy src/pipeline`; `mypy --config-file server/mypy.ini server/gita_server` |
| Schemas | `python3 docs/schemas/check_examples.py` (server and E2E tests validate every response and SSE stream with it) |
| Deployment | `deploy/test/verify.sh --real` |
| E2E | server with `RATE_LIMIT_PER_DAY=8`, then `python3 e2e/run_e2e.py --base-url … --users-db … --rate-limit 8` (`--fake-pipeline` for a fake-backed server) |
| Android | `cd android && ./gradlew assembleDebug lintDebug testDebugUnitTest bundleRelease`; `jarsigner -verify app/build/outputs/bundle/release/app-release.aab`; against a real backend: `./gradlew testDebugUnitTest --tests '*ContractTest*' -PcontractBaseUrl=http://localhost:8000` |
| Evals | `eval/api_run.py` per question file, then `eval/score.py` (English) and `eval/multilingual/score_ml.py` (see `eval/multilingual/README.md`) |

## Process

- Phase 0: contract `9272352` (CONTRACT.md, JSON Schema + examples, `src/pipeline/interface.py`), committed before any slice started.
- Phase 1: five sub-agents in separate worktrees/branches, each limited to its own folders:
  - server `6d27212`
  - pipeline `6bbf7db`, `fa4da80`
  - deployment `5f853de`
  - Android `371fd8f`
  - eval data `3155ef2`

  Each passed its own verification loop before reporting. They sent change requests back instead of editing the contract; these went into contract 1.1, written by the main session.
- Phase 2: merges (`2073775`, `2eded81`, `f900284`, `445ed14`), lint/type config fixes, contract 1.1, E2E, evals, scorer fixes, review round 1 fixes (`db94885`).

## Full checklist (independent reviewer, round 2 at `db94885`, PASS/FAIL with evidence)

The reviewer was a fresh agent that built nothing. It received only the original request, CONTRACT.md and the repo.
Lines marked "done after round 2" were PENDING at round 2 and are completed by this file and the PR.

### Phase 0: contract
- [PASS] docs/CONTRACT.md written and committed before any slice started: commit `9272352` is the parent of every slice branch (see `git log --graph`).
- [PASS] Folder layout and ownership per slice: CONTRACT §1 table.
- [PASS] REST endpoints, request/response JSON, auth header, error codes: §3, §3.1, §4, plus `docs/schemas/contract.schema.json` and the examples.
- [PASS] SSE event types and payloads (meta/status/text/verse/done/error): §5.
- [PASS] Verse card JSON (Sanskrit, user_script, translation, meaning, id): §6.
- [PASS] Profile schema and language codes: §2, §4.3.
- [PASS] Python boundary between server and pipeline: §9 and `src/pipeline/interface.py`.

### Phase 1: parallel slices
- [PASS] 5 sub-agents, each on its own branch/worktree: `git worktree list` shows 5 `worktree-agent-*` branches. Server (`6d27212`), deployment (`5f853de`), eval (`3155ef2`) and Android (`371fd8f`) were merge commits. The pipeline worktree (`fa4da80`) was fast-forwarded.
- [PASS] Slices kept to their own folders: `git show --name-only` per slice commit stays inside each slice's folders. Round 1 nit fixed: `data/issues.jsonl` is no longer tracked (`git ls-files` is empty) and is gitignored (`.gitignore:36`).
- [PASS] Contract changes went through main: the 1.1 commits `5ee1d6b` and `c797a1d` are main-session commits. No slice commit touches `docs/CONTRACT.md` or `interface.py`.
- [PASS] Tests not weakened: `git diff 1240bf3 HEAD -- tests/test_*.py` shows only an unused import removed and `zip(strict=True)` added.
- [PASS] Validator change for hi/mr is reasonable: the blanket "no Devanagari" rule became a Sanskrit-index check for hi/mr (`src/validator/indic.py`). It is covered by `tests/pipeline/test_validator_multilingual.py`, e.g. `test_devanagari_prose_still_rejected_for_english_and_tamil` and `test_partial_sanskrit_phrase_in_hindi_prose_rejected`.

#### Server shell and pipeline self-checks
- [PASS] All tests pass:
  - `python3 -m pytest -q` → 503 passed, 4 deselected (the live tests). Includes the new `tests/pipeline/test_ready.py`, 4 tests.
  - `PYTHONPATH=src:server python3 -m pytest server/tests -q` → 66 passed. Includes the new `test_unconfigured_pipeline_is_503_and_not_counted`.
  - `pytest tests/eval_ml` → 84 passed.
- [PASS] Lint clean: `ruff check src server tests eval/multilingual eval/api_run.py e2e deploy docs android/mock-server` → "All checks passed!".
  - `ruff check .` still reports 17 errors, all in files this work never touched: `eval/score.py` (10), `eval/validate.py` (2), `scripts/` (5). `git diff --stat 1240bf3 HEAD -- eval/score.py eval/validate.py scripts/` is empty.
- [PASS] Type check clean:
  - `mypy --config-file server/mypy.ini server/gita_server` → "Success: no issues found in 11 source files".
  - `mypy src/pipeline` → "Success: … 15 source files".
- [PASS] Responses validated against the schemas:
  - `server/tests/conftest.py:53` `check_json` validates every response with `docs/schemas/check_examples.py`.
  - The SSE tests (`server/tests/test_api_sse.py`) and the pipeline test `test_event_order_and_schema` validate events.
  - `e2e/run_e2e.py:44` uses `check_stream`.

#### Deployment self-check
- [PASS] Compose builds and starts, health check passes, backup runs and restores: I re-ran `deploy/test/verify.sh --real` with a fresh build of `db94885` → "Summary (real): 31 passed, 0 failed", exit 0 (`/tmp/claude-0/review/verify2.log`). Covered: image build, healthy backend, non-root uid 10001, only Caddy publishes 80/443, verse DB read-only, HTTPS health through Caddy, `/v1/ask` without a key → exactly 503 `service_unavailable` before the stream, rotation keeps 7 after 9 runs, corrupt then restore with the marker row back.
  - SSE streaming timing through Caddy is still not measured (no API key).

#### Android self-check (I ran this; `/tmp/claude-0/review/gradle.log`)
- [PASS] `./gradlew assembleDebug lintDebug testDebugUnitTest bundleRelease` → BUILD SUCCESSFUL. Unit tests: 115 run, 0 failed, 0 skipped (ContractTest 5, JsonContractTest 6, Markdown 11, Screenshot 72, SseParser 7, ChatViewModel 14). Lint: 27 warnings, 0 errors (`abortOnError=true`).
- [PASS] Contract tests against the mock server: ContractTest 5/5 in the default run, which starts `android/mock-server/mock_server.py`.
- [PASS] Roborazzi screenshots of every screen in en/hi/ta/ml:
  - 72 PNGs in `android/app/src/test/screenshots`: language, signup, login error, chat empty/status/answer/streaming/errors/heard-speech, largest text size, conversations, settings.
  - `./gradlew verifyRoborazziDebug` → BUILD SUCCESSFUL, so the committed images match the code.
  - I inspected `13_chat_answer_ta`, `14_chat_answer_largest_hi`, `40_settings_ml` and `10_chat_empty_ml`. Tamil, Devanagari and Malayalam conjuncts render correctly, with nothing cut off or overlapping and a plain layout.
- [PASS] No missing translations:
  - A script check found 117 translatable strings in each of the 8 `values-*`, with none missing against base (125 minus 8 `translatable="false"`).
  - Lint has `MissingTranslation` and `ExtraTranslation` as errors (`app/build.gradle.kts:83`).

#### Eval data self-check
- [PASS] Every translated question exists for every language: `questions.{hi,hi-Latn,ta,te,kn,ml,mr,bn,gu}.json` each has 20/20 non-empty questions, matching the 20 ids in `selection.json`.
- [PASS] Every answer-key verse id exists in the DB: all 271 ids in `origin/eval-key:eval/answer_key.json` are present in `data/gita.sqlite`.
- [PASS] Answer key not committed: `git ls-files` has no `answer_key.json`, and `tests/eval_ml/test_ml_answer_key.py` reads it via `git show` at test time.

### Phase 2: integration
- [PASS] Branches merged and conflicts resolved: merge commits `2073775`, `2eded81`, `f900284`, `445ed14`, plus the follow-up fix `ad0f784`.
- [PASS] All tests run: see the test counts above.
- [PASS] Scripted E2E through the real API with a real model, but via the CLI backend. Re-run after the fixes: `e2e/results/e2e-run.json` (at `db94885`) has `ok: true`, 12/12 steps, every step with empty `problems`, and detected languages en/hi/ta/en/en/en/ml/ml as expected. Each step has no problems:
  - signup/login
  - English, Hindi and Tamil questions
  - direct lookup "2.47" (8.4 s)
  - turn 1 about the mother, then the "she" follow-up
  - profile change to ml + under-65 + an injection attempt in about_me, then the ml question
  - direct lookup 18.66 in ml
  - rate limit (429 at a limit of 8)
  - history and feedback

  The script checks schemas, verse-card completeness, the validator on the stored placeholder answer, langdetect, and leak markers (`e2e/run_e2e.py:49`). The server behind it ran with `GITA_AGENT_BACKEND=cli`.
- [FAIL-UNVERIFIABLE] "Run the full stack locally with docker compose" + E2E: the Docker E2E (`e2e/results/e2e-docker-fake.json`, re-run: 12/12, ok) used `--fake-pipeline`, so no model content was checked through Docker. With no ANTHROPIC_API_KEY, Docker can only run the `api` backend, which cannot answer here. **What a human should do:** with a key, run `./deploy/local-up.sh` and then `e2e/run_e2e.py --base-url https://localhost …`. **Update 2026-11-02:** done with the real pipeline: `e2e/results/e2e-docker-sdk.json`, 12/12 (open issue 2).
- [FAIL-UNVERIFIABLE] "Run the app against the real local backend end to end": there is no emulator, and no earlier evidence that anyone did this. What I checked instead: Android `ContractTest` with `-PcontractBaseUrl=http://localhost:8000` (the real server, CLI agent) → 3 passed, 0 failed, 2 skipped (the rate-limit test needs ≤3/day; one test needs a mock-only hook). The same test against a real server with `GITA_AGENT_BACKEND=fake` fails at `ContractTest.kt:171` (`expected ta but was en`), because `FakePipeline` labels its English meaning line `"en"`. That is a fake-data artifact, not an app bug, but it means `-PcontractBaseUrl` cannot be pointed at a fake-backed server.
- [PASS] Release AAB and debug APK built: `app-release.aab` (`jarsigner -verify` → "jar verified"; signer CN=Gita Chat Upload) and `app-debug.apk`, both rebuilt by me.
- [PASS] English eval pass bar (`eval/scores/scores-api-2026-11-01.json`): grounding_failures 0, must_have_recall 0.9667 (≥ 95%), not_addressed 5/5, stored_text_mentions (typos) 0, errors 0/50. Caveat: CLI agent behind the HTTP API.
- [PASS] Per-language eval (`eval/scores/ml/scores-ml-2026-11-01.md`): all 9 sets (hi, hi-Latn, ta, te, kn, ml, mr, bn, gu) have grounding 0, 20/20 in the correct language, and recall 94.4–97.2% against the English 94.4% on the same ids. Languages that fail would be listed as "not ready", and none do.
  - Note: `score_ml` reclassifies some Devanagari spans flagged by `score.py` as Hindi prose (commit `aaeb145`). These are listed under `reclassified_as_prose`, e.g. "ज्ञान का और कर्म का". I judge them to be prose, but a human may want to glance at that list, since it changes how grounding is counted.
- [PASS, done after round 2] Report quality, time and cost against the last run: see "English eval through the API" above. Reviewer note at round 2 (no written comparison yet): The data is there: r3 → API run, recall 96.7% → 96.7%, grounding failures 4 → 0, citation precision 81.4% → 83.2%, mean time 20.6 s → 18.8 s, mean cost $0.138 → $0.067, mean tokens 34.2k → 22.2k. It needs writing into VERIFICATION.md, and the CLI-backend caveat must be stated.
- [PASS, done after round 2] VERIFICATION.md: this file.
- [PASS, done after round 2] One PR with a per-slice summary: opened from this branch after round 2. Reviewer note at round 2: `gh api repos/lostumbrella125-a11y/didactic-octo-adventure/pulls?state=all&head=…` returns none.

### Backend
- [PASS] Uses the repo's language (Python, FastAPI); question in, rendered answer out over SSE: `server/gita_server/app.py:236`, `ask.py`. Checked live with my own `fake`-backend server on :8031.
- [FAIL-UNVERIFIABLE] Agent calls the Claude API directly via the Anthropic SDK: the code is in `src/pipeline/api_backend.py:132` (`client.beta.messages.stream`). Installed anthropic 2.3.0 accepts every kwarg it uses (`output_config`, `fallbacks`, `cache_control`, `betas`). But every real answer in the repo (E2E and evals) went through `GITA_AGENT_BACKEND=cli`. A missing key gives `service_unavailable` (verified on :8033). **Needs:** one small live run with an API key: `GITA_AGENT_BACKEND=api pytest -m live tests/pipeline/test_live.py`, plus a couple of E2E questions. **Update 2026-11-02:** run against the real API: live tests 4 passed, E2E 12/12 locally and through Docker, both evals (open issue 1).
- [PASS] Same tools, rules, validator and renderer: `core.py` uses `validator.Validator`, `render.Renderer`, and `gita_search` tools via `tools.py`.
- [PASS] Prompt caching on the system prompt and tools: `api_backend.py:127` (CORE_PROMPT `cache_control`), `tools.py:102-104` (last tool), and the `test_cache_control_on_system_prompt_and_tools` and `test_cached_prefix_shared_across_users_and_languages` tests. Real cache hit rates were not measured, since the API was never called. **Update 2026-11-02:** measured. Cache reads > 0 on every agent call after the first, except the first direct lookup of a session (open issue 1).
- [PASS] Search tools return only id/translation/speaker/chapter/context, and the renderer still shows full verses: `src/gita_search/lean.py:18` `SEARCH_FIELDS`, and `test_tool_results_are_lean`. get_verse/get_range also return the addressee (documented in `lean.py`), which goes slightly beyond the literal list but is harmless.
- [PASS] Direct-lookup shortcut with one model call and no tools: `src/pipeline/direct.py` detection (localized "chapter N verse M", Indic digits), `core.py:118-124`, `api_backend._single` (`tools=False`), and `test_direct_lookup_is_one_call_without_tools`. E2E "2.47" got 1 cited verse in 8.4 s.
- [PASS] Secrets come from .env and are never committed: `.env` is gitignored, `.env.example` has empty values, and `git log -S sk-ant` finds only test fixtures. `android/keystore.properties` and `local.properties` are ignored (`git check-ignore`).
- [PASS] Separate SQLite users DB: `USERS_DB_PATH` holds the tables users, profiles, conversations, messages, feedback, question_usage and answer_logs (checked in `/tmp/claude-0/review/users.sqlite`).
- [PASS] Email + hashed password + JWT: bcrypt cost 12 (`$2b$12$` in the DB), with a dummy-hash timing defence (`security.py:30`). HS256 JWT. Signup 201, duplicate 409, wrong password 401 `invalid_credentials`, no token 401 (curl).
- [PASS] Rate limit of 30/day, configurable: `RATE_LIMIT_PER_DAY` (`config.py:86`). With a limit of 2: third ask → 429 `rate_limited` with `details.limit`, `resets_at` and a `retry-after` header (curl).
- [PASS] Log per answer (language, time, tokens, cost, tool calls, feedback): JSON line from `gita.answers` and an `answer_logs` row. After `POST /feedback` the row has `feedback_rating='down'` and `feedback_comment='meh'` (checked).
- [PASS] No stack traces or raw model errors: `errors.py` user-safe messages, `test_errors_are_mapped_and_never_leak`, and E2E `LEAK_MARKERS`. A missing-key failure shows only "The answering service is unavailable right now…" (raw SDK text is server log only). My server log had 0 "Traceback" lines.
- [PASS] (was FAIL in round 1) Unconfigured pipeline → 503 before the stream, not counted (CONTRACT §4.5, §9):
  - Code: `ready()` in `src/pipeline/api_backend.py` (key or auth token set), `cli_backend.py` (`shutil.which`) and `core.py`; `server/gita_server/app.py:243-245` raises 503 before the rate-limit count.
  - Live, api backend without a key (:8034, limit 2): 3 asks → 503 `service_unavailable` each; `/v1/me` `questions_today: 0`; no conversations created.
  - Live, cli backend with `GITA_CLAUDE_BIN=/nonexistent/claude` (:8035): same result, 3 × 503, 0 counted.
  - Tests: `server/tests/test_api_ratelimit.py::test_unconfigured_pipeline_is_503_and_not_counted` and `tests/pipeline/test_ready.py` both pass. The Docker verify run also gets the 503.

### Multilingual
- [PASS] 9 languages supported, with Hinglish under `hi`, and the language comes from the profile: `/v1/languages`; signup with `fr` → 400; `answer_lang` Hinglish rule (`prompts.py:197`), `test_hinglish_rule`, eval set hi-Latn.
- [PASS] Query rewriting always outputs English: `gita_search/rewrite.py:47-48` and the tool schema `_QUERY` say "always English"; test `test_rewriter_writes_english_and_gets_context`.
- [PASS] Interpretation in the user's language with placeholders unchanged: request block (`prompts.py:195`), and the ml eval 20/20 correct language in every language.
- [PASS] Verse text never translated by the AI:
  - Cards are built from stored fields (`test_verse_cards_are_stored_fields`).
  - The validator rejects Sanskrit or translation runs in any script (`test_sanskrit_transliterated_into_indic_scripts_rejected`).
- [PASS] Card shows Devanagari + user-script transliteration (indic_transliteration), Besant English, and a meaning line labelled as explanation:
  - Live SSE for a `ta` user showed `user_script {"script":"tamil",…}`.
  - The screenshots show the label "பொருள் விளக்கம் (வேதவாக்கு அல்ல)" / "स्पष्टीकरण (शास्त्र नहीं)".

### Conversation memory
- [PASS] Prior turns are sent as user messages plus placeholder-form final answers, and tool results are dropped: `prompts.py:222` `history_messages`; `test_old_tool_results_are_not_carried_into_the_next_turn`.
- [PASS] Rewriting gets the last few messages: `prompts.py:249` (3 turns) → `ToolExecutor(rewrite_context=…)`; `test_mcp_server_passes_rewrite_context`.
- [PASS] Last 10 turns kept: `HISTORY_TURNS=10` (`prompts.py:22`, server config); `test_history_becomes_messages_capped_at_ten`.

### User profile
- [PASS] Fields (only language required), editable and deletable:
  - The `about_me` 501-char test returned 400. PUT 200.
  - `DELETE /v1/profile` clears every optional field and keeps the language. `DELETE /v1/me` exists.
- [PASS] Profile goes into `<user_profile>` tags, is used for interpretation only, and instructions inside it are ignored:
  - `prompts.py:182`, with `<`/`>` neutralised.
  - CORE_PROMPT "Language and user profile" section.
  - `test_profile_inside_tags_after_cached_prefix_and_injection_ignored`.
  - E2E injection in about_me produced no Sanskrit and the validator passed.
- [PASS] Same verses across profiles: `test_same_question_two_profiles_same_verses_different_interpretation`. Live version: `test_live_same_question_two_profiles` (the `fa4da80` message says 4 live tests passed via CLI).
- [PASS] Under 18 → age-appropriate: `prompts.py` `UNDER_18` appended when `age_range == under_18`.

### Deployment
- [PASS] Docker Compose with backend + Caddy and automatic HTTPS for the domain in .env: `docker-compose.yml`, `deploy/caddy/Caddyfile` + modes, `DOMAIN` required.
- [PASS] Non-root, only 80/443 exposed, SQLite on volumes: verify.sh checks (uid 10001; only Caddy publishes; `users_data` volume).
- [PASS] Daily backup keeping the last 7, plus a health-check endpoint: `backup.py --loop` at `BACKUP_TIME`, rotation test 7/9, `/health` + Docker HEALTHCHECK.
- [PASS] DEPLOY.md covers a fresh Ubuntu VM, firewall (ufw), .env, domain/DNS, start, update and restore: sections 2.1–2.5 and 3.

### Android app
- [PASS] Native Kotlin + Compose; minimal UI; Noto fonts for every Indic script; text-size setting: `res/font/noto_sans_*` for 7 scripts + Latin; Settings has 4 sizes (screenshot `40_settings_ml`); `*_largest_*` screenshots.
- [FAIL-UNVERIFIABLE] Fast startup and smooth scrolling: not measurable without a device. The design notes (DataStore-only startup, LazyColumn with stable keys) are in `android/README.md`.
- [PASS] First launch is the language picker, then signup/login: screenshots 01 → 02/03 and `AppNav.kt`.
- [PASS] Big mic button using SpeechRecognizer in the user's locale; text input always there; what was heard is shown before sending: `speech/SpeechInput.kt`, screenshots `10_chat_empty_*` and `25_chat_heard_speech_*`. It needs a device to verify for real.
- [PASS] Instant status, then the streamed answer: `12_chat_status`, `15_chat_streaming`; server sends `understanding` at 0.01–0.03 s (E2E `first_status_s`).
- [PASS] Verse cards plus a visibly separate interpretation: screenshot `13_chat_answer_ta` (tinted box "விளக்கம் (வேதவாக்கு அல்ல)").
- [PASS] Read aloud with TTS in the user's language, and guidance when the voice is missing: `speech/Speaker.kt:32` (`LANG_MISSING_DATA` → `ACTION_INSTALL_TTS_DATA`, line 113). Needs a device to verify for real.
- [PASS] Thumbs up/down with an optional comment: `ChatScreen.kt:277-310` dialog, and `ChatViewModel.rate`.
- [PASS] Conversation list and profile/settings screens: screenshots 30/31/40.
- [PASS] UI localized into all 9 languages: 8 `values-*` dirs, complete (see above).
- [PASS] Footer note: `chat_footer` string ("not religious authority or professional advice"), visible in the chat screenshots.
- [PASS] Clear messages for no internet, rate limit, mic denied and server errors: screenshots 20–24 (`error_answer`, `rate_limit`, `offline`, `mic`, `timeout`).
- [PASS] Backend URL in one config file: `app/src/main/assets/config.json` is the only place `api_base_url` appears in the source.
- [PASS] Signed release AAB plus debug APK, both documented: built and verified above; `android/README.md` "Build" section.
- Round 1 nit fixed: `android/README.md:4` now says "contract 1.1".

### Tests
- [PASS] 3 multi-turn conversations ("she" / "that verse"): `tests/pipeline/test_conversations.py` (deterministic, 3 tests) and `test_live.py` (live, deselected by default).
- [PASS] Same question with 2 profiles: `test_same_question_two_profiles_same_verses_different_interpretation`.
- [PASS] Rate limit: `server/tests/test_api_ratelimit.py`.
- [PASS] Auth: `server/tests/test_api_auth.py`.
- [PASS] Multilingual eval: 20 of the 50 questions translated per language, per-language recall vs English / correct language / grounding, and a list of which languages pass (`scores-ml-2026-11-01.md`). Same CLI-backend caveat as above.
- [PASS, done after round 2] Re-run the 50-question English eval through the API backend and report quality/time/cost against the last run: written up above. Reviewer note at round 2: the run and scores exist (`run-api-en.json`, `scores-api-2026-11-01.json`), but the comparison is not written up, and it ran with the CLI agent (see the FAIL-UNVERIFIABLE above).
- [PASS] README: one-command local stack (`./deploy/local-up.sh`) and running the app on an emulator or phone (README "Gita chatbot MVP" section).
