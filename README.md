# Bhagavad Gita verse database

All 700 verses of the Bhagavad Gita, one record per verse, built only from openly licensed or
public-domain sources by scripts in this repo.

| File | What |
|---|---|
| `data/gita.json` | 700 verse records (list, in order) |
| `data/gita.sqlite` | Same records in table `verses`, plus `extra_verses` and `build_log`; search index tables `verses_fts`, `verse_embeddings`, `index_meta` |
| `data/extra_verses.json` | Besant's extra chapter-13 verse, which is not part of the 700 (see below) |
| `data/build_log.json` | Every numbering mismatch, parsing irregularity and alignment decision made during the build |
| `data/corrections.json` | Hand-checked text corrections applied by the build, and the reviewed Devanagari/IAST differences that were left alone |
| `data/FIXES.md` | Every correction (verse, field, before, after, source used) and every problem found but not changed |
| `SOURCES.md` | Source URLs, editions, licenses, and the sources that were considered but not used |
| `sources/raw/` | Snapshot of the downloaded source files (SHA-256 in `MANIFEST.sha256`) |
| `scripts/` | `fetch_sources.py`, `build.py`, `validate.py`; parsers in `scripts/gita/` |
| `src/gita_search/` | Search tools (Python module + MCP server) over `data/gita.sqlite`, see [Search tools](#search-tools-mcp-server) |
| `src/agent/`, `src/validator/`, `src/render/` | Answering agent that can't misquote: placeholders, validator, renderer, see [Answering agent](#answering-agent-no-misquotes) |
| `src/pipeline/`, `server/`, `android/`, `deploy/` | Chatbot MVP: answer pipeline, API server, Android app, deployment, see [Gita chatbot MVP](#gita-chatbot-mvp-android-app--self-hosted-backend) |

**License of the data:** CC BY-NC-SA 4.0, because the IAST transliteration comes from GRETIL under
that license. Sanskrit and English are public domain. Details are in `SOURCES.md`.

## Gita chatbot MVP: Android app + self-hosted backend

A native Android app (Kotlin + Jetpack Compose) talks to a self-hosted FastAPI backend that runs
the answering pipeline below (search tools, agent, validator, renderer, `data/gita.sqlite`) through
the Claude API. The API, the SSE events, the verse card and the server/pipeline boundary are
specified in [`docs/CONTRACT.md`](docs/CONTRACT.md) (JSON Schema in `docs/schemas/`). Test results,
eval results and open issues are in [`VERIFICATION.md`](VERIFICATION.md).

| Part | Where | Docs |
|---|---|---|
| Server shell: auth (email + bcrypt, JWT), profile, conversations, rate limit, SSE, logging | `server/gita_server/` | this section |
| Answer pipeline: Anthropic SDK agent with prompt caching, lean tool results, direct lookup, 9 languages, memory, profile | `src/pipeline/` (+ `src/validator`, `src/render`, `src/gita_search`) | `src/pipeline/README.md` |
| Deployment: Docker Compose, Caddy (automatic HTTPS), daily backups, health check | `Dockerfile`, `docker-compose.yml`, `deploy/` | `DEPLOY.md` |
| Android app, its mock server and tests | `android/` | `android/README.md` |
| Multilingual eval and API eval runner | `eval/multilingual/`, `eval/api_run.py` | `eval/multilingual/README.md` |
| Conversation benchmark: simulated multi-turn users through the real server, scorecard, run-vs-run compare | `eval/convo/` | `eval/convo/README.md` |
| Scripted end-to-end test | `e2e/run_e2e.py` | below |

Languages: English, Hindi (Hinglish questions get Hinglish answers), Tamil, Telugu, Kannada,
Malayalam, Marathi, Bengali, Gujarati. Verse text is never generated or translated: cards show the
stored Devanagari, a deterministic transliteration into the user's script (`indic_transliteration`),
Besant's English, and a one-line explanation in the user's language labelled as explanation.

### Run the whole stack locally (one command)

Needs Docker with the Compose plugin and free ports 80/443.

```bash
./deploy/local-up.sh
```

On first run this creates `.env` from `.env.example` with a random `JWT_SECRET`, builds the image
(includes the embedding model) and starts backend, Caddy and the backup service. Put your
`ANTHROPIC_API_KEY` in `.env` for real answers, then `docker compose up -d`. Health:
`curl -k https://localhost/health`. The Android emulator reaches it at `http://10.0.2.2` (port 80).
Server deployment, updates, backups and restore: `DEPLOY.md`.

Without Docker (development):

```bash
pip install -r requirements.txt -r server/requirements.txt
```

```bash
JWT_SECRET=$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))') PYTHONPATH=src:server uvicorn gita_server.app:app --port 8000
```

`GITA_AGENT_BACKEND=cli` runs the same pipeline through an authenticated Claude Code CLI instead of
the API (local development and evals without an API key); `GITA_AGENT_BACKEND=fake` gives a fixed
answer with no model at all.

### Run the app on an emulator or phone

1. Start a backend: the local stack above, uvicorn on port 8000, or the mock server
   `python3 android/mock-server/mock_server.py --host 0.0.0.0 --port 8000`.
2. Set `debug_api_base_url` in `android/app/src/main/assets/config.json` (or, for a deployed
   server, the `gitaServerUrl` build setting: `./gradlew assembleDebug -PgitaServerUrl=https://your.domain`,
   see `android/README.md`; a phone checklist is in `docs/PHONE_TEST.md`): `http://10.0.2.2:8000` for uvicorn/mock on the emulator (default),
   `http://10.0.2.2` for the Docker stack, `http://localhost:8000` on a USB phone after
   `adb reverse tcp:8000 tcp:8000`, or your computer's LAN IP on Wi-Fi.
3. Build and install:

```bash
cd android && ./gradlew installDebug
```

Signed release AAB for Google Play internal testing (`./gradlew bundleRelease`) and the debug APK
(`./gradlew assembleDebug`) are documented in `android/README.md`, including where the upload key
lives (outside the repo) and the Play Console steps.

### Tests

```bash
python3 -m pytest -q
```

```bash
PYTHONPATH=src:server python3 -m pytest server/tests -q
```

```bash
cd android && ./gradlew testDebugUnitTest lintDebug
```

```bash
deploy/test/verify.sh --real
```

End to end through a running server (start it with `RATE_LIMIT_PER_DAY=8`):

```bash
python3 e2e/run_e2e.py --base-url http://localhost:8000 --users-db var/users.sqlite --rate-limit 8
```

Live pipeline tests (call the model): `GITA_AGENT_BACKEND=cli python3 -m pytest -m live tests/pipeline/test_live.py`.
Evals through the API: see `eval/multilingual/README.md`.

## Repository workflow

- `main` is the single source of truth. Everything that belongs to the project is on `main`.
- New work: create a short-lived branch from `main`, open one PR into `main`, merge it once its
  checks pass, then delete the branch.
- Don't stack PRs on other unmerged PRs. If work depends on an open PR, wait for that PR to merge
  and branch from the updated `main`.
- The `eval-key` branch holds the hidden answer key (`eval/answer_key.json`). It is never merged
  into `main` and is read only by the scorer (`eval/score.py`, given the key via
  `git show origin/eval-key:eval/answer_key.json`).
  It also holds the conversation benchmark's hidden personas, goals and expected verses
  (`eval/convo/key.json`), read by `eval/convo/run.py` and `eval/convo/scorecard.py` the same way.
- Tags under `archive/*` (for example `archive/claude/nice-ptolemy-78pg3l`) keep the history of
  the old branches that were folded into `main` during the cleanup on 2026-11-01.
- Checks to run before merging:

  ```bash
  python3 scripts/build.py && PYTHONPATH=src python3 -m gita_search.index && python3 scripts/validate.py
  ```

  ```bash
  pip install -r requirements.txt && python3 -m pytest
  ```

  `scripts/build.py` rewrites `data/gita.sqlite` without the search index tables, so rebuild the
  index (second command in the first block) before running the tests, or restore the committed file
  with `git checkout -- data/gita.sqlite`.

## Record format

```json
{
 "id": "2.47", "chapter": 2, "verse": 47,
 "sanskrit": "कर्मण्येवाधिकारस्ते मा फलेषु कदाचन ।\nमा कर्मफलहेतुर्भूर्मा ते सङ्गोऽस्त्वकर्मणि ॥",
 "transliteration": "karmaṇy evādhikāras te mā phaleṣu kadācana |\nmā karma-phala-hetur bhūr mā te saṅgo 'stv akarmaṇi ||",
 "translation": "Thy business is with the action only, never with its fruits; so let not the fruit of action be thy motive, nor be thou to inaction attached.",
 "translator": "Annie Besant (The Bhagavad-Gita, 4th ed., 1922)",
 "speaker": "Krishna",
 "addressee": "Arjuna",
 "context": "Krishna turns to the discipline of action performed without attachment to its results.",
 "context_generated": true,
 "speaker_basis": "continues from speaker line 'श्रीभगवानुवाच' before 2.11 (Besant)",
 "sources": {"sanskrit": "Besant 1922 (Wikisource rev 9206900), printed as 2.47",
             "transliteration": "GRETIL BhG 2.47",
             "translation": "Besant 1922 (Wikisource rev 9206900), printed as 2.47"}
}
```

- **sanskrit / translation**: Besant 1922 (Wikisource transcription). **transliteration**: GRETIL root text.
  Text is copied as found, apart from the source-checked corrections listed in `data/FIXES.md`. The only other changes: the printed verse number at the end of a verse (`॥ ४७ ॥`,
  `||47||`) is removed (the danda is kept), footnote markers are dropped, and an opening speaker
  line (*X uvāca*) is moved out of the verse text into `speaker`. A speaker line that falls **inside**
  a verse (only 1.21 and 1.28) stays in the text where Besant prints it: `अर्जुन उवाच ।` as its own
  line in `sanskrit`, and "Arjuna said:" mid-sentence in `translation`.
- **speaker**: from the *uvāca* lines in the Sanskrit. A line like `अर्जुन उवाच` sets the speaker
  for that verse and every following verse until the next *uvāca* line. `श्रीभगवानुवाच` ("the Blessed
  Lord said") is recorded as `Krishna`. `speaker_basis` names the line each verse relies on. GRETIL's
  speaker lines and Besant's English "X said:" lines are used as cross-checks; differences are in the log.
- **speaker_secondary**: present only on 1.21 and 1.28, the two verses where the speaker changes
  mid-verse. `speaker` follows the conventional attribution (1.21 → Arjuna, 1.28 → Sanjaya, giving the
  usual totals Krishna 574, Arjuna 84, Sanjaya 41, Dhritarashtra 1); `speaker_secondary` names the
  other voice in the verse. The rule is `SPLIT_VERSE_PRIMARY` in `scripts/build.py`. In SQLite the
  column is NULL on all other verses.
- **addressee**: follows from the speaker by the Gita's frame dialogue: Dhritarashtra↔Sanjaya,
  Arjuna↔Krishna.
- **context**: **generated** for this database (`context_generated: true`), not source text. It is
  one neutral sentence per passage (107 passages, in `scripts/gita/contexts.py`), so neighbouring
  verses of the same passage share a sentence.
- Numbering is the standard 700-verse count: 47, 72, 43, 42, 29, 47, 30, 28, 34, 42, 55, 20, 34, 27, 20, 24, 28, 78.

## Rebuild

Python 3.9+ with only the standard library; nothing to install. (`validate.py` uses
`indic_transliteration` for its Devanagari→IAST check if it is installed, and the repo's own
`scripts/gita/translit.py` otherwise.)

```bash
python3 scripts/build.py
```

```bash
python3 scripts/validate.py
```

`build.py` reads the committed snapshot in `sources/raw/`. To download the sources again (Wikisource
and GRETIL may have changed since the snapshot; the build warns if a file no longer matches
`MANIFEST.sha256`):

```bash
python3 scripts/fetch_sources.py --refresh
```

`validate.py` checks that there are 18 chapters with the standard verse counts (700 total), that ids
are unique and in order, that no field is empty, that every verse has a speaker and addressee from
{Krishna, Arjuna, Sanjaya, Dhritarashtra}, that the speaker totals are 574 / 84 / 41 / 1 and
`speaker_secondary` appears only on 1.21 and 1.28, that context is flagged as generated, that the scripts
are right (Devanagari in `sanskrit`, none in `transliteration`), and that SQLite matches the JSON.
It also runs the text checks described in `data/FIXES.md`: no stray or wrong characters, dandas and
avagraha marks consistent, the Devanagari converted to IAST matching the stored transliteration
(every reviewed difference is pinned in `data/corrections.json`), and every translation identical
to the source snapshot and free of text from the neighbouring verses.
Current result: `700 verses in 18 chapters; speakers: Krishna 574, Arjuna 84, Sanjaya 41, Dhritarashtra 1` and `OK: all checks passed`.

## Gaps and issues found

Everything below is recorded item by item in `data/build_log.json` (157 entries, 54 of them the corrections from `data/FIXES.md`; also in the SQLite
`build_log` table).

**1. The translation is Besant's (1922), not Telang's (1882).** Telang was preferred, but it can't be
used per verse. sacred-texts.com blocks scripted access with a Cloudflare challenge, and we did not
try to get around it. More importantly, every copy we could reach (archive.org scans, the Wikisource
transcription) shows that Telang's translation is continuous prose with no verse numbers. Splitting it
into 700 verses would mean inventing boundaries. Besant 1922 is public domain, prints the Sanskrit
with every verse numbered, and supplies both `sanskrit` and `translation`. See `SOURCES.md`.

**2. Verse-numbering mismatches (logged, not merged silently)**
- *Chapter 13*: Besant (like the `gita/gita` dataset) has 35 verses. Her 13.1 is Arjuna's question
  "prakṛtiṃ puruṣaṃ caiva …", which the standard 700-verse count and GRETIL leave out. It is kept in
  `data/extra_verses.json`, and Besant 13.N is stored as 13.(N−1). Each record's `sources` field
  shows the number Besant printed.
- *Chapter 1*: GRETIL's edition has 46 verses. It prints 1.26 and 1.36 as six-line verses, so the
  boundaries of 1.27–1.47 shift by half a verse. GRETIL's lines were matched to Besant's lines
  (letter-level alignment), and the transliteration of standard 1.27–1.47 was regrouped from them (21
  `resegmented` entries). In those verses a GRETIL verse-end mark `||` can appear in the middle of
  the line.
- *GRETIL file structure*: 10 root verses have no `BhG c.v` section header (2.35, 10.26, 15.6, 15.9,
  15.13, 15.16, 16.9, 16.13, 17.4, 17.14). One section is headed "Verses6-7" (12.6–7). Four section
  headers announce a different verse range than the text under them (1.20-23, 1.37, 5.8, 16.1). Two
  verse-end marks are malformed (`||35|||`, `||20|`). A stray `[*ENDNOTE]` follows 18.61. All of these
  were parsed from the text as it stands and logged.

**3. Besant transcription issues (text kept as printed)**
- Wikisource flags 39 printed readings as [sic]. We keep the printed text; the suggested readings are in the log.
- English verse markers: blank at 10.31 and 11.8, misprinted at 17.19 (printed "(20)") and 18.14
  (printed "(15)"); malformed at 3.42, 6.23, 8.20, 9.14 (printed "(42" etc.) and 18.32 (printed "32)").
  English is paired with the Sanskrit verse it follows, not with the printed marker.
- 2.6: the transcription has an ASCII `:` where the visarga `ः` belongs. Left as transcribed.
- The invocation "ॐ" / "Aum." printed above 1.1 is not part of verse 1.1.

**4. Speakers**
- A speaker change falls mid-verse at 1.21 and 1.28: Besant prints `अर्जुन उवाच` inside the verse.
  By the conventional attribution, 1.21 is assigned to Arjuna and 1.28 to Sanjaya; the other voice is
  in `speaker_secondary`. Arjuna speaks from 1.22 and 1.29 on.
- Quoted speech inside narration keeps the narrator as speaker, since speakers come only from
  *uvāca* lines. For example, 1.3–1.11 are Duryodhana's words to Drona inside Sanjaya's report, and
  are recorded as Sanjaya → Dhritarashtra. The context sentence says so.
- GRETIL has no speaker line at 1.24, 6.1, 14.21, 14.22, 17.1 and 17.2, where Besant has one;
  Besant's is used. Besant's English has no "X said:" line at 6.33 and 11.32, though the Sanskrit has one.

**5. Other**
- `sanskrit` (Besant) and `transliteration` (GRETIL) come from different editions. Small reading and
  spelling differences between them are not reconciled. GRETIL's Gauḍīya edition, for instance,
  hyphenates compounds (`karma-phala-hetur`). Every verse's two texts match closely at the letter
  level (all above 0.8 similarity, otherwise the build would log it).
- `addressee` is assigned by rule from the speaker, not read from the text.

## Search tools (MCP server)

`src/gita_search/` lets a Claude agent query the database. The five search tools are available as a
plain Python module and as an MCP server named `gita` (registered in `.mcp.json`). The server has
a sixth tool, `report_data_issue`, for the agent to log suspected data errors.

| Tool | What it does |
|---|---|
| `get_verse(id)` | One verse by id, e.g. `"2.47"` |
| `get_range(chapter, start, end)` | Consecutive verses, inclusive |
| `keyword_search(query, speaker?, chapter?, limit=10)` | SQLite FTS5 full-text search with BM25 ranking over translation, context and transliteration |
| `semantic_search(query, speaker?, chapter?, limit=10)` | Cosine similarity against an embedding of each verse's translation + context |
| `hybrid_search(query, speaker?, chapter?, limit=10)` | Both of the above, combined by reciprocal rank fusion (k = 60), with query rewriting on by default |
| `report_data_issue(verse_id, field, description)` | Logs a suspected error in a stored field (typo, transliteration that doesn't match the Devanagari, ...) as one JSON line in `data/issues.jsonl` (`GITA_ISSUES_PATH` to change), with the stored value at report time. The only tool that writes anything; it never changes the verse data |

- **Records are returned exactly as stored.** `get_verse` returns the same dict as the matching
  entry in `data/gita.json` (a test checks all 700). `get_range` returns a list of them. Search tools
  return `[{"rank", "score", "verse": <record>}]` (hybrid also adds `keyword_rank` and
  `semantic_rank`; `null` means that method didn't retrieve the verse). Ranking data is kept outside
  the record, and no tool generates or rewrites text.
- **Errors are explicit.** A malformed id (`"2.47a"`, `"BG 2.47"`) or a verse that doesn't exist
  (`"2.73"`, `"19.1"`) raises an error that names the valid range. It never returns a nearest match.
  The same goes for an out-of-chapter range, an unknown speaker, a chapter outside 1–18 and a limit
  outside 1–50. Over MCP these come back as tool errors (`isError: true`) with the same message.
- `speaker` is one of Krishna, Arjuna, Sanjaya, Dhritarashtra (case-insensitive).
- Keyword queries are plain text. Each word is quoted, so FTS syntax in the input is treated as text.
  Common English stopwords are dropped and the remaining words are OR-ed. Diacritics are optional:
  `karmani` matches `karmaṇi`.
- Embeddings come from **BAAI/bge-small-en-v1.5** (384-dim), run locally through `fastembed`/ONNX
  Runtime. No API key is needed. The text embedded per verse is `translation + "\n" + context`.
  The vectors (float32, about 1 MB) are stored in `data/gita.sqlite`, so only queries need the model.
  The model is downloaded once (about 130 MB) to `~/.cache/gita-search/fastembed`; set
  `GITA_MODEL_CACHE` to change that.
- The index is only ever added next to `verses`, never written into it, and `validate.py` still
  passes. `index_meta` stores a fingerprint of the indexed text. If `verses` changes without a
  re-index, search tools raise "index is out of date" instead of returning wrong results.

### Install

```bash
pip install -r requirements.txt
```

### Build the index

The committed `data/gita.sqlite` already contains the index. Rebuild it after `scripts/build.py`
(which recreates the SQLite file) or after changing the model or the embedded text:

```bash
PYTHONPATH=src python3 -m gita_search.index
```

`--skip-embeddings` rebuilds only the keyword index, which takes under a second. Embedding all 700
verses takes about 2 minutes on CPU.

### Run the server

Claude Code picks the server up from `.mcp.json` when started in this folder (approve it, then check
`/mcp`):

```json
"gita": { "command": "bash", "args": ["scripts/mcp/gita.sh"] }
```

To run it by hand (stdio):

```bash
bash scripts/mcp/gita.sh
```

To add it to Claude Code from another directory:

```bash
claude mcp add gita -- bash /path/to/repo/scripts/mcp/gita.sh
```

The server loads the vectors and the model in the background at startup, so the first semantic query
doesn't wait for them. Set `GITA_DB` to point the tools at a different SQLite file.

### Use from Python

```python
import sys; sys.path.insert(0, "src")
import gita_search as gita

gita.get_verse("2.47")["translation"]
gita.hybrid_search("acting without attachment to results", speaker="Krishna", limit=5)
```

### Tests

```bash
python3 -m pytest
```

Tests cover each tool, including the 2.47 lookup, speaker and chapter filters, invalid and malformed
ids, out-of-range arguments, missing or stale index detection, and calls through an in-process MCP
client. Semantic and hybrid tests are skipped, with the reason shown, if the embedding model can't be
loaded.

### Search flow (`hybrid_search`)

`hybrid_search` reads the question before it searches. The steps run in this order:

1. **Verse references go straight to a lookup.** `"2.47"`, `"2:47"`, `"BG 2.22"`, `"Gita 6:5"`,
   `"chapter 4 verse 7"`, `"verse 7 of the fourth chapter"`, `"verses 62 and 63 of chapter 2"`,
   `"2.62-64"` and `"2.47 and 3.19"` are answered with `get_verse` / `get_range`, and no search
   runs. Each result has `"route": "reference"` and score 1.0. All the named verses are returned
   (up to 50), whatever `limit` is. A reference to a verse that doesn't exist (`"2.73"`) raises the
   same error `get_verse` does. Chapter numbers above 18 and verse 0 don't count as references, so
   `"20.5%"` or `"version 2.0"` are searched as text.
2. **A named speaker or chapter becomes a filter.** A speaker counts only when they're the one
   speaking: "what does Arjuna ask", "Krishna says", "Arjuna's question", "according to the Lord".
   "A devotee dear to Krishna" doesn't count. A chapter counts when the question names exactly one
   ("in chapter 3", "the sixth chapter", "the last chapter"). A `speaker` or `chapter` you pass
   yourself always wins. If the detected filters match no verse, the search runs again without them.
3. **Query rewriting** (on by default). Claude (`claude-opus-5-5`, low effort, JSON
   output) turns the question into 3–5 Gita concepts, worded the way Besant's 1922 translation
   words them. For example, "I'm angry at my mom" becomes anger and wrath, speech causing no
   annoyance, one's own duty, and being equal-minded. The original question and each rewrite are
   searched separately (keyword + semantic, as before), with the same filters. Each one's top 10
   are fused by reciprocal rank fusion (k = 60), and the top `limit` (default 10) are returned.
   With rewriting on, each result also has `query_ranks`: the rank each query gave the verse.

Rewriting is **on by default**. Turn it off per call with `rewrite=False`, per instance with
`GitaSearch(rewrite=False)`, or for the process (including the MCP server) with `GITA_REWRITE=0`.
It uses the Anthropic API when `ANTHROPIC_API_KEY` is set, and otherwise the same request through
an authenticated Claude Code CLI (`CLIRewriter`); `GITA_REWRITER=api|cli` forces one. When
rewriting is on only by default and the rewriter fails, the search runs on the original question
alone and logs a warning (the plan records `rewrite_error`); an explicit `rewrite=True` raises
`RewriteError` instead. Set `GITA_REWRITE_MODEL` to use a
different model. You can pass any `str -> list[str]` callable as `rewriter=`; the tests use a stub.
`route=False` and `detect_filters=False` turn steps 1 and 2 off.

To compare the two modes, or to see the plan (route, references, filters, queries) without
searching:

```bash
PYTHONPATH=src python3 -m gita_search.cli "I'm angry at my mom" --no-rewrite
```

```bash
PYTHONPATH=src python3 -m gita_search.cli "I'm angry at my mom" --rewrite
```

```python
gita.plan("What does Arjuna ask in chapter 3?")
# {'route': 'search', 'speaker': 'Arjuna', 'chapter': 3, 'detected': {...}, 'queries': [...], ...}
```

The tests are in `tests/test_query.py` (every reference, speaker and chapter form) and
`tests/test_search_flow.py` (routing, filters, rewriting on and off).

## Answering agent (no misquotes)

The agent never types verse text. It cites verses with placeholders, and the renderer fills them
in from `data/gita.sqlite`, so all verse text in a final answer is the stored text.

| Placeholder | Renders as |
|---|---|
| `{{verse:2.47}}` | Full verse card: Sanskrit, transliteration, Besant translation, speaker |
| `{{verse:2.62-2.63}}` | One card per verse in the range (same chapter, every verse must exist) |
| `{{quote:16.21\|Triple is the gate of this hell}}` | `“Triple is the gate of this hell” (16.21)` |

Pipeline (`src/agent/runner.py`): **question → agent → validator → renderer → answer**.

1. **Agent** (`src/agent/`): `claude -p` with only the gita MCP server and the system prompt in
   `src/agent/prompt.py`. The prompt's rules: cite only through placeholders; never "correct" stored
   text and never mention typos or stored-text problems in the answer (report them with
   `report_data_issue` instead); before answering, check that every part of the question has verses
   and that the neighbouring verses of each cited verse have been read; and use the same answer structure every time: one line on
   whether the Gita directly addresses the question, then the relevant verses, then an application marked
   **Interpretation (not scripture)**.
   **Tool limit:** at most 8 tool rounds per attempt (a round is one turn of tool calls; parallel calls
   count once). If the agent still wants tools after 8 rounds, the CLI stops it and the same session
   is resumed once with all tools disallowed, asking for the final answer from what it has read.
2. **Validator** (`src/validator/`): checks everything outside placeholders. These are errors:
   Devanagari; IAST words; 3+ words of a stored transliteration typed without diacritics; a quoted span
   mostly made of translation wording (exact or not); a quote in scriptural English
   (thee/thou/-eth) that matches no verse; 6+ consecutive words of a translation, even unquoted; an
   unclosed placeholder; any sentence about typos, misprints or problems in the stored text or database
   (`data_issue`). Bad placeholders and a missing interpretation section are warnings. If an answer
   fails, the agent gets one retry with the list of problems. If the retry also fails, every offending span is
   replaced with `[removed: unverified verse text]`; a sentence about stored-text problems is removed
   without a marker.
3. **Renderer** (`src/render/`): replaces placeholders with stored text. A `{{quote}}` is shown only if
   its text is an exact substring of that verse's stored translation; otherwise the full verse card is shown
   instead. Invalid ids, invalid ranges and malformed placeholders are removed. The renderer never guesses which verse was meant.
   All of these are logged (logger `gita.render`, plus `RunResult.render_events`).

```bash
PYTHONPATH=src python3 -m agent "A coworker keeps insulting me and I want revenge."
```

```bash
PYTHONPATH=src python3 -m agent -v --log-file answers.jsonl "What is 2.47 about?"
```

```bash
PYTHONPATH=src python3 -m agent --render-only draft.md
```

`--log-file` appends one JSON line per question with every attempt, validator issue and render event,
plus `metrics`: tool calls, tool rounds, whether the final answer was forced, wall time, tokens and
estimated cost (summed over attempts; cost is the CLI's `total_cost_usd`, plus query rewriting done by
the search tools, which the MCP server reports through `GITA_USAGE_LOG`). The same summary is
logged at INFO on logger `gita.runner` (`-v`).
`--render-only` validates and renders a file you wrote, with no agent call. The model defaults to
`claude-opus-5-5` (`--model` or `GITA_AGENT_MODEL` to change it), and it needs the Claude Code CLI.

Tests: `tests/test_render.py`, `tests/test_validator.py`, `tests/test_runner.py`. They need no network (the
runner tests use a fake agent). `tests/fixtures/eval_misquotes_2026-11-01.json` holds the four answers
that failed grounding in the 2026-11-01 eval, copied verbatim: 18.66 (transliteration "corrected"),
2.22 (sandhi changed), 16.21 ("triple gate of this hell") and 6.38 ("is destroyed like a rent cloud").
The validator rejects all four. After redaction, none of their errors remain.

## Web tools (MCP servers)

`.mcp.json` also sets up five web-tool MCP servers for Claude Code (besides `gita`, above). All of them use the Chromium at `/opt/pw-browsers`.

| Tool | MCP name | Use it for |
|---|---|---|
| Playwright MCP | `playwright` | The default choice: clicking, typing, filling forms, logging in, JavaScript-heavy pages |
| Chrome DevTools MCP | `chrome-devtools` | Everything Playwright does, plus network requests, console logs and performance traces |
| Crawl4AI | `crawl4ai` | Free bulk scraping: page → markdown, whole-site crawl, CSS-schema JSON extraction, YouTube transcripts |
| browser-use | `browser-use` | A second browser driver to try when a site blocks Playwright |
| Firecrawl MCP | `firecrawl` | Hosted scraper that gets past anti-bot checks; can map sites and run searches |

### Setup

```bash
bash scripts/setup-web-tools.sh
```

Running it again only installs what's missing. Then start `claude` in this folder and approve the project MCP servers (`/mcp` shows their status).

**Firecrawl key:** best set `FIRECRAWL_API_KEY` as an environment variable in the cloud environment settings (survives new VMs). Or put it in `~/.config/vani-web-tools/firecrawl.env` (this VM only):

```
FIRECRAWL_API_KEY=fc-...
```

Without a key, only `firecrawl_scrape` and `firecrawl_search` work, and they're rate-limited.

### Notes
- `crawl4ai` runs `scripts/mcp/crawl4ai_server.py`, a small local server built on the `crawl4ai` PyPI package. Its tools are `crawl_url`, `crawl_site`, `extract_structured` and `youtube_transcript`.
- Python Playwright is pinned to 1.63.0 because that version matches the preinstalled Chromium build.
- YouTube often blocks transcript requests from cloud/datacenter IPs. They do work from a home connection.
