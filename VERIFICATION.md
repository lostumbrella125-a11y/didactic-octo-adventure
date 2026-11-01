# Verification

Gita chatbot MVP (native Android app + self-hosted backend), branch `claude/peaceful-johnson-gdbxm6`.
Contract: [`docs/CONTRACT.md`](docs/CONTRACT.md) (1.1). Date: 2026-11-01.

## Summary

| | |
|---|---|
| Independent review | 2 rounds. Round 1: 76 PASS, 1 FAIL, 4 unverifiable, 4 pending. The FAIL (a missing API key used up a user's daily question) was fixed in `db94885`. Round 2 at `db94885`: **77 PASS, 0 FAIL, 4 FAIL-UNVERIFIABLE**, and 3 pending items that this file and the PR complete. |
| Python tests | `python3 -m pytest -q`: 520 passed (4 live tests deselected; includes 17 new tests in `tests/eval_ml/test_ml_sanskrit_still_flagged.py` showing that real Sanskrit in Devanagari and IAST, from all 700 verses, is still flagged in Hindi/Marathi answers) · `PYTHONPATH=src:server python3 -m pytest server/tests -q`: 66 passed · `android/mock-server`: 20 passed |
| Lint / types | ruff clean on every file this work added or changed; mypy clean for `src/pipeline` and `server/gita_server` |
| Android | `./gradlew assembleDebug lintDebug testDebugUnitTest bundleRelease`: BUILD SUCCESSFUL; 115 unit tests (72 of them screenshots); signed AAB verifies (`jar verified`) |
| Deployment | `deploy/test/verify.sh --real`: 31 passed, 0 failed (reviewer, fresh build of `db94885`) |
| E2E, real model | `e2e/run_e2e.py`: 12/12 steps (`e2e/results/e2e-run.json`). **The agent behind the API was the Claude Code CLI backend**, see open issue 1 |
| E2E, Docker stack | 12/12 with `--fake-pipeline` (`e2e/results/e2e-docker-fake.json`). No real-model answers through Docker, see open issue 2 |
| English eval | Passes every bar: grounding failures 0, must-have recall 96.7%, not_addressed 5/5, typo mentions 0 |
| Multilingual eval | All 9 sets ready (hi, Hinglish, ta, te, kn, ml, mr, bn, gu) |

**Most important caveat.** This sandbox has no `ANTHROPIC_API_KEY`. So every real-model answer behind
the HTTP API (E2E and both evals) came from the pipeline's `cli` backend. That backend uses the
same prompts, tools, validator, renderer and SSE events, but runs the agent through an
authenticated Claude Code CLI. The production `api` backend (Anthropic SDK, prompt caching,
`src/pipeline/api_backend.py`) is covered only by unit tests with a scripted fake client. It has
never called the real API. The first thing to do with a key is open issue 1.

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
context only) and fewer tool calls. Cost is what the CLI reports. With the `api` backend, prompt
caching on the system prompt and tool definitions should lower it further, but that is unmeasured
(open issue 1). Time to first SSE status event was 0.01–0.03 s (E2E `first_status_s`).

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

## Open issues

1. **Anthropic SDK backend never run against the real API (FAIL-UNVERIFIABLE).** No API key here. With a key:
   `GITA_AGENT_BACKEND=api python3 -m pytest -m live tests/pipeline/test_live.py -s`, then
   `e2e/run_e2e.py` against a server with `GITA_AGENT_BACKEND=api`, then rerun the evals (commands in
   `eval/multilingual/README.md`). Check that the stream events and `fallbacks` / `tool_choice: none`
   are accepted, and that `usage.cache_read_input_tokens` > 0 from the second request on.
   **Attempted 2026-11-01 (follow-up session): still not run.** The session that was meant to run it
   had no `ANTHROPIC_API_KEY` in its environment, and `api.anthropic.com` bypasses the proxy, so no key
   was injected there either. `GITA_AGENT_BACKEND=api python3 -m pytest -m live tests/pipeline/test_live.py -s`
   gave 4 failed: each request ended in `service_unavailable` with 0 model calls, logged as
   `TypeError: Could not resolve authentication method`. The SDK E2E, the Docker real-pipeline E2E, both
   SDK evals, the cache-hit check and the CLI vs SDK comparison table are therefore still open. No SDK
   numbers are reported anywhere in this file. A key set in the environment settings reaches only
   sessions started after it was added.
2. **No real-model answers through the Docker stack (FAIL-UNVERIFIABLE).** The Docker image runs only the `api` backend.
   Here it was verified with the fake pipeline: E2E 12/12, `verify.sh --real` 31/31. Without a key the
   stack returns a clean `503 service_unavailable`. With a key: `./deploy/local-up.sh`, then
   `e2e/run_e2e.py --base-url http://127.0.0.1 --users-db <copy of the users volume>`.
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
   `data/FIXES.md`. The other English [sic] notes were not reviewed.
7. **Smaller known limits:**
   - In a range placeholder `{{verse:A-B}}` only the last card carries the meaning line (CONTRACT §6).
   - The conversation list shows the first 50 (no "load more" in the app yet).
   - A stream in progress is cut when the backend is updated (`stop_grace_period` 30 s; answers can take up to 120 s; documented in DEPLOY.md).
   - A pipeline thread that is stuck after a timeout keeps running until it returns.
   - Building the Docker image inside this sandbox needs the proxy CA (handled by `verify.sh`).
   - `ruff check .` shows 17 errors in files that predate this work (`eval/score.py`, `eval/validate.py`, `scripts/`).
   - The server and root pytest suites run as two commands (their `conftest` helpers would clash in one process).
   - `FakePipeline`'s meaning lines are English, so the Android contract test can't target a fake-backed server.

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
- [FAIL-UNVERIFIABLE] "Run the full stack locally with docker compose" + E2E: the Docker E2E (`e2e/results/e2e-docker-fake.json`, re-run: 12/12, ok) used `--fake-pipeline`, so no model content was checked through Docker. With no ANTHROPIC_API_KEY, Docker can only run the `api` backend, which cannot answer here. **What a human should do:** with a key, run `./deploy/local-up.sh` and then `e2e/run_e2e.py --base-url https://localhost …`.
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
- [FAIL-UNVERIFIABLE] Agent calls the Claude API directly via the Anthropic SDK: the code is in `src/pipeline/api_backend.py:132` (`client.beta.messages.stream`). Installed anthropic 2.3.0 accepts every kwarg it uses (`output_config`, `fallbacks`, `cache_control`, `betas`). But every real answer in the repo (E2E and evals) went through `GITA_AGENT_BACKEND=cli`. A missing key gives `service_unavailable` (verified on :8033). **Needs:** one small live run with an API key: `GITA_AGENT_BACKEND=api pytest -m live tests/pipeline/test_live.py`, plus a couple of E2E questions.
- [PASS] Same tools, rules, validator and renderer: `core.py` uses `validator.Validator`, `render.Renderer`, and `gita_search` tools via `tools.py`.
- [PASS] Prompt caching on the system prompt and tools: `api_backend.py:127` (CORE_PROMPT `cache_control`), `tools.py:102-104` (last tool), and the `test_cache_control_on_system_prompt_and_tools` and `test_cached_prefix_shared_across_users_and_languages` tests. Real cache hit rates were not measured, since the API was never called.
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
