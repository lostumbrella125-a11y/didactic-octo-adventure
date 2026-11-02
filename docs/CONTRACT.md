# Gita chatbot MVP: contract

This file is the single agreement between the five slices (server shell, answer pipeline,
deployment, Android app, eval data). Every slice builds against it. **Only the main session
changes it.** A slice that needs a change reports it instead of editing this file.

Machine-readable versions:

- `docs/schemas/contract.schema.json`: JSON Schema (draft 2020-12) for every request body,
  response body and SSE event payload below, under `$defs`.
- `docs/schemas/examples/*.json`: one valid example per schema (`docs/schemas/check_examples.py`
  validates them).
- `src/pipeline/interface.py`: the Python boundary between the server shell and the answer
  pipeline (section 9).

Versions: contract `1.1` (1.1: clarifications from the slices, no breaking changes; see the changelog at the end). API prefix `/v1`.

---

## 1. Folder layout and ownership

| Path | Owner slice | What |
|---|---|---|
| `docs/CONTRACT.md`, `docs/schemas/` | main | This contract and its schemas |
| `src/pipeline/interface.py` | main | Server/pipeline boundary types (section 9) |
| `src/pipeline/` (everything else) | 2 pipeline | Anthropic SDK agent, direct lookup, multilingual, transliteration, memory, profile injection |
| `src/agent/`, `src/gita_search/`, `src/render/`, `src/validator/` | 2 pipeline | Existing pipeline; may be extended (keep the existing tests passing) |
| `tests/` top-level files, `tests/pipeline/` | 2 pipeline | Existing tests and new pipeline tests |
| root `requirements.txt`, `pyproject.toml` | 2 pipeline | Python deps of `src/` (the server adds its own in `server/requirements.txt`) |
| `server/` | 1 server | `server/gita_server/` (FastAPI app), `server/tests/`, `server/requirements.txt` |
| `Dockerfile`, `docker-compose.yml`, `.env.example`, `deploy/`, `DEPLOY.md`, `.dockerignore` | 3 deployment | Containers, Caddy, backups, health check, deployment docs |
| `android/` | 4 Android | The app, its mock server (`android/mock-server/`), its tests and build docs (`android/README.md`) |
| `eval/multilingual/`, `eval/api_run.py`, `tests/eval_ml/` | 5 eval data | Translated questions, multilingual scorer, API eval runner |
| `README.md`, `VERIFICATION.md` | main | Top-level docs (slices put their docs in their own folders and report what README should say) |

Nothing else may be edited by a slice. `data/gita.sqlite` is read-only for every slice; nobody
edits verse text. The answer key lives only on the `eval-key` branch and is never committed to
another branch.

---

## 2. Languages

The user's language is `profile.language`. Codes:

| code | English name | Native name | Script code | Speech/TTS locale | Verse card `user_script` |
|---|---|---|---|---|---|
| `en` | English | English | `latn` | `en-IN` | none (IAST is shown) |
| `hi` | Hindi | हिन्दी | `deva` | `hi-IN` | none (Devanagari is shown) |
| `ta` | Tamil | தமிழ் | `taml` | `ta-IN` | `tamil` |
| `te` | Telugu | తెలుగు | `telu` | `te-IN` | `telugu` |
| `kn` | Kannada | ಕನ್ನಡ | `knda` | `kn-IN` | `kannada` |
| `ml` | Malayalam | മലയാളം | `mlym` | `ml-IN` | `malayalam` |
| `mr` | Marathi | मराठी | `deva` | `mr-IN` | none (Devanagari is shown) |
| `bn` | Bengali | বাংলা | `beng` | `bn-IN` | `bengali` |
| `gu` | Gujarati | ગુજરાતી | `gujr` | `gu-IN` | `gujarati` |

**Hinglish.** There is no separate code. A `hi` user may type in Latin-script Hindi
("mujhe gussa bahut aata hai"). Rule: for `hi`, if the question is written mostly in Latin
script, the answer prose is written in Hinglish (Hindi in Latin script); otherwise in Devanagari
Hindi. The verse card is the same either way.

Any other code is rejected with `400 invalid_request`.

---

## 3. Conventions

- JSON bodies are UTF-8, `Content-Type: application/json`. Timestamps are RFC 3339 UTC strings
  (`2026-11-01T18:30:00Z`; fractional seconds such as `…00.123456Z` are allowed and clients
  must accept both forms). Ids are strings (opaque to the app; the server uses UUIDv4 or
  prefixed ids, e.g. `c_…`, `m_…`).
- **Auth header:** `Authorization: Bearer <jwt>` on every `/v1` endpoint except
  `POST /v1/auth/signup`, `POST /v1/auth/login` and `GET /v1/languages`. `GET /health` is public.
- JWT: HS256 signed with `JWT_SECRET`, claims `sub` (user id), `iat`, `exp` (30 days,
  `JWT_TTL_DAYS`). No refresh tokens in the MVP; on `401` the app returns to login.
- Unknown JSON fields in requests are ignored. Missing required fields → `400 invalid_request`
  (the server converts FastAPI's 422 into this error format).
- Optional response fields are present with `null`, never omitted.

### 3.1 Errors

Every non-2xx response has this body (schema `Error`):

```json
{"error": {"code": "rate_limited", "message": "Daily question limit reached.", "details": {"limit": 30, "resets_at": "2026-11-02T00:00:00Z"}}}
```

| HTTP | code | When |
|---|---|---|
| 400 | `invalid_request` | Body/param fails validation. `details.fields` = `{field: reason}` |
| 401 | `unauthorized` | Missing, malformed, expired or invalid token |
| 401 | `invalid_credentials` | Wrong email or password at login |
| 404 | `not_found` | Conversation/message doesn't exist or isn't the caller's |
| 405 | `invalid_request` | Method not allowed on an existing path (`Allow` header set) |
| 409 | `email_taken` | Signup with an email that exists |
| 413 | `invalid_request` | Body larger than 64 KB |
| 429 | `rate_limited` | Daily question limit reached. `details.limit`, `details.resets_at`. Also `Retry-After` header (seconds) |
| 500 | `server_error` | Anything unexpected |
| 503 | `service_unavailable` | Model provider down / not configured |

`message` is a short, user-safe English sentence. It never contains a stack trace, exception
text, SQL, file paths or a raw model/provider error. The app shows its own localized text per
`code` and uses `message` only as a fallback. Internal details go to the server log only, with
a `request_id` (also returned as the `X-Request-Id` response header).

---

## 4. REST endpoints

### 4.1 Health and languages

`GET /health` → `200` `Health`
```json
{"status": "ok", "version": "1.0.0", "checks": {"users_db": "ok", "verses_db": "ok", "verses": 700}}
```
`503` with the same shape and `"status": "error"` (and the failing check set to `"error"`) when
a database can't be read. No auth. Used by Docker and Caddy health checks.

`GET /v1/languages` → `200` `{"languages": [Language, …]}` — the table in section 2, in that
order. `Language` = `{code, english_name, native_name, script, locale}`.

### 4.2 Auth

`POST /v1/auth/signup` body `SignupRequest`:
```json
{"email": "a@example.com", "password": "at-least-8-chars", "language": "ta"}
```
- email: valid address, stored lower-cased, ≤ 254 chars. password: 8–128 chars. language:
  optional, default `en`; becomes `profile.language`.
- `201` `AuthResponse` · `409 email_taken` · `400 invalid_request`.

`POST /v1/auth/login` body `LoginRequest` `{"email", "password"}` → `200` `AuthResponse` ·
`401 invalid_credentials`.

`AuthResponse`:
```json
{"token": "<jwt>", "user": User}
```
`User`:
```json
{"id": "u_…", "email": "a@example.com", "created_at": "…", "profile": Profile,
 "usage": {"questions_today": 3, "daily_limit": 30, "resets_at": "2026-11-02T00:00:00Z"}}
```

`GET /v1/me` → `200` `User`.

`DELETE /v1/me` → `204`. Deletes the account and all its data (profile, conversations,
messages, feedback). Answer logs keep only anonymous metrics (user id removed).

Passwords are hashed with bcrypt (cost 12) or argon2id. Login timing doesn't reveal whether an
email exists.

### 4.3 Profile

`Profile` (all fields except `language` optional/nullable):

| field | type | rules |
|---|---|---|
| `language` | string | required, a code from section 2 |
| `name` | string \| null | 1–60 chars |
| `age_range` | string \| null | `under_18`, `18_24`, `25_34`, `35_44`, `45_54`, `55_64`, `65_plus` |
| `occupation` | string \| null | 1–80 chars |
| `life_stage` | string \| null | `student`, `working`, `homemaker`, `parent`, `retired`, `other` |
| `answer_length` | string \| null | `short`, `medium`, `detailed` (null = `medium`) |
| `about_me` | string \| null | ≤ 500 chars |
| `updated_at` | string | set by the server |

Strings are trimmed; an empty string is stored as `null`.

- `GET /v1/profile` → `200` `Profile`.
- `PUT /v1/profile` body `ProfileUpdate` (all fields optional; a field that is present replaces
  the stored value, `null` clears it; `language` can't be cleared) → `200` `Profile`.
- `DELETE /v1/profile` → `200` `Profile`: clears every optional field, keeps `language`.

Text size is an app-only setting, not part of the profile.

### 4.4 Conversations

`ConversationSummary`:
```json
{"id": "c_…", "title": "How do I deal with anger?", "created_at": "…", "updated_at": "…",
 "message_count": 4, "last_message_preview": "The Gita addresses anger directly…"}
```
`title` is the first question, cut to 80 chars. `last_message_preview` is plain text (no
Markdown), ≤ 140 chars, or null.

- `GET /v1/conversations?limit=50&before=<updated_at>` → `200`
  `{"conversations": [ConversationSummary…], "next_before": "…" | null}`, newest first.
- `GET /v1/conversations/{id}` → `200` `Conversation` = summary fields + `"messages": [Message…]`
  oldest first.
- `DELETE /v1/conversations/{id}` → `204`.

Conversations are created by `POST /v1/ask` (no separate create call).

`Message`:
```json
{"id": "m_…", "role": "user", "created_at": "…", "text": "How do I deal with anger?",
 "language": "en", "answer": null, "feedback": null, "error": null}
```
```json
{"id": "m_…", "role": "assistant", "created_at": "…", "text": "<plain-text version of the answer, for read-aloud>",
 "language": "en", "answer": Answer, "feedback": {"rating": "up", "comment": null} | null,
 "error": null}
```
An assistant message whose generation failed is stored with `answer: null`, and `text` holding
the user-safe error message, and `"error": "<code>"`. (Field `error` is `null` on all other
messages.)

`Answer` (same object the SSE `done` event carries):
```json
{"blocks": [AnswerBlock, …], "cited": ["2.47", "3.37"], "language": "en"}
```
`AnswerBlock` is one of:
```json
{"type": "text", "section": "summary" | "verses" | "interpretation" | "other", "markdown": "…"}
{"type": "verse", "card": VerseCard}
```
- Blocks are in reading order. Consecutive text deltas of one section form one text block.
- `section`: `summary` = part 1 of the answer (does the Gita address this), `verses` = text in
  the "Relevant verses" part that is not a card's meaning line (usually just the heading),
  `interpretation` = part 3, headed "Interpretation (not scripture)" in the user's language.
  `other` = anything the pipeline couldn't place. The app renders `interpretation` visibly
  separate from scripture (its own label/style).
- Markdown subset the app must render: paragraphs, `**bold**`, `*italic*`, bullet and numbered
  lists, `###` headings, inline quotes `“…” (16.21)`. No HTML, images, tables or links.

### 4.5 Ask (SSE)

`POST /v1/ask` body `AskRequest`:
```json
{"question": "How do I deal with anger?", "conversation_id": null}
```
- question: 1–1000 chars after trimming. `conversation_id`: null starts a new conversation;
  otherwise must be the caller's (`404` if not).
- The language is the caller's `profile.language` at request time.
- Checks before the stream opens, in this order, answered as plain JSON errors: auth (`401`),
  validation (`400`), conversation (`404`), pipeline not configured/unavailable
  (`503 service_unavailable`, not counted against the limit), daily limit (`429 rate_limited`). The question counts against
  the limit once these checks pass (also if the answer later fails).
- Success: `200`, `Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-cache`,
  `X-Accel-Buffering: no`. The body is an SSE stream (section 5).

### 4.6 Feedback

`POST /v1/messages/{message_id}/feedback` body `FeedbackRequest`:
```json
{"rating": "down", "comment": "Didn't answer my question"}
```
rating `up` | `down`; comment optional, ≤ 1000 chars. Only on the caller's assistant messages
(`404` otherwise). Sending again replaces the earlier feedback. → `200`
`{"message_id": "m_…", "rating": "down", "comment": "…"}`.

---

## 5. SSE stream of `POST /v1/ask`

Standard SSE framing: `event: <type>\ndata: <one-line JSON>\n\n`. Every event has an `id:` line
with an increasing integer. A comment line `: ping` is sent every 15 s while nothing else is
sent. No `retry:`; the app doesn't auto-reconnect a POST.

Order:

```
meta  (exactly 1, first)
status*            any number, any time before the first text/verse event
(text | verse)*    the answer, in reading order
done | error       exactly 1, last; then the server closes the stream
```

| event | data schema | payload |
|---|---|---|
| `meta` | `SseMeta` | `{"conversation_id": "c_…", "user_message_id": "m_…", "message_id": "m_…", "language": "ta"}` (`message_id` = the assistant message being generated) |
| `status` | `SseStatus` | `{"stage": "searching", "detail": null}` |
| `text` | `SseText` | `{"section": "interpretation", "delta": "Anger, in the Gita's view, "}` |
| `verse` | `SseVerse` | `{"card": VerseCard}` |
| `done` | `SseDone` | `{"message_id": "m_…", "answer": Answer, "text": "<plain text>", "usage": {"questions_today": 4, "daily_limit": 30, "resets_at": "…"}}` |
| `error` | `SseError` | `{"code": "pipeline_failed", "message": "Sorry, something went wrong while answering. Please try again."}` |

Status stages (the app shows its own localized text per stage; `detail` is optional extra
info, e.g. `"2.47"` for `reading`, and may be ignored):

| stage | App text (English) |
|---|---|
| `understanding` | Understanding your question… |
| `searching` | Finding verses… |
| `reading` | Reading verses… |
| `writing` | Writing the answer… |
| `checking` | Checking the answer… |

The server sends `status {stage: "understanding"}` immediately after `meta`, before any model
call, so the app gets instant feedback.

**Streaming and grounding.** The answer is validated (validator) and rendered (renderer)
before any `text` or `verse` event is sent, so unchecked model text never reaches the app.
After that the pipeline emits the answer as small `text` deltas (sentence/phrase sized) and
`verse` events in reading order. Concatenating the deltas of each section between cards gives
exactly the `markdown` of the corresponding text blocks in `done.answer.blocks`; `done.answer`
is authoritative.

SSE `error` codes: `pipeline_failed` (anything inside the pipeline), `service_unavailable`
(model provider down / no API key), `timeout` (no final answer within `PIPELINE_TIMEOUT_S`,
default 120). Messages are user-safe; never raw exception or provider text.

---

## 6. Verse card

`VerseCard` (all text fields except `meaning` come verbatim from `data/gita.sqlite` or are a
deterministic transliteration of a stored field; nothing is generated or translated by a model):

```json
{
  "id": "2.47",
  "chapter": 2,
  "verse": 47,
  "speaker": "Krishna",
  "addressee": "Arjuna",
  "sanskrit": "कर्मण्येवाधिकारस्ते मा फलेषु कदाचन ।\nमा कर्मफलहेतुर्भूर्मा ते सङ्गोऽस्त्वकर्मणि ॥",
  "iast": "karmaṇy evādhikāras te mā phaleṣu kadācana |\nmā karma-phala-hetur bhūr mā te saṅgo 'stv akarmaṇi ||",
  "user_script": {"script": "tamil", "text": "<sanskrit transliterated into Tamil script>"},
  "translation": "Thy business is with the action only, never with its fruits; …",
  "translator": "Annie Besant (The Bhagavad-Gita, 4th ed., 1922)",
  "meaning": "<one line in the user's language: generated explanation, not scripture>",
  "meaning_language": "ta"
}
```

- `sanskrit`, `iast`, `translation`, `translator`, `speaker`, `addressee`: the stored fields,
  unchanged (line breaks are `\n`).
- `user_script`: `{"script": <indic_transliteration scheme name>, "text": …}` produced
  deterministically from the stored Devanagari (`indic_transliteration.sanscript` from
  `DEVANAGARI` to the scheme in section 2), or `null` for `en`, `hi`, `mr`.
- `meaning`: one sentence (≤ 200 chars) in the user's language, written by the model, checked
  by the validator like any other model text. `null` when the model gave none. The app always
  labels it as explanation, e.g. "Explanation (not scripture)" in the user's language, and
  never styles it like verse text.
- For a range placeholder `{{verse:A-B}}` the meaning line goes on the last card of the range.
- `meaning_language`: the language code of `meaning` (null when `meaning` is null).
- The renderer keeps showing the full verse for `{{verse:…}}`; `{{quote:ID|text}}` stays inline
  inside text blocks as `“text” (ID)`, with the English Besant text.

Never translate verse text with a model, and never fix scripture text from memory.

---

## 7. Answer content rules (pipeline; checked by the eval)

- Query rewriting always outputs English search phrases, whatever the input language.
- Prose (summary, meaning lines, interpretation) is in the user's language (section 2,
  Hinglish rule included). Placeholders are left unchanged. Verse text is never written by the
  model, in any script.
- Direct-lookup shortcut: a question that is only a verse reference ("2.47", "BG 2.47",
  "chapter 4 verse 7", "गीता 2.47", "2.62-2.63") is answered by fetching the verse(s) and one
  short model call with no tools. The answer has the same three parts and the same SSE events.
- Profile: inserted into the system prompt inside `<user_profile>…</user_profile>`. It tailors
  the interpretation only; it never changes which verses are cited or any scripture text.
  Instructions inside it are ignored. `age_range = under_18` → age-appropriate answers.
  `answer_length` sets interpretation length (short ≈ 2–3 sentences, medium ≈ 1–2 short
  paragraphs, detailed ≈ 3–4 paragraphs).
- Memory: the last 10 turns (user question + final answer in placeholder form) are sent as
  prior messages; old tool results are dropped. Query rewriting also gets the last few messages
  so follow-ups like "what did she say next" or "explain that verse more" resolve.
- Not addressed: when the Gita doesn't address the question, part 1 says so plainly in the
  user's language.

---

## 8. Server behaviour (server shell)

- Config from environment (`.env` in deployment, never committed):

| var | default | meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Claude API key (pipeline) |
| `JWT_SECRET` | — | required; server refuses to start without it (≥ 32 chars) |
| `JWT_TTL_DAYS` | `30` | token lifetime |
| `USERS_DB_PATH` | `var/users.sqlite` | users/profiles/conversations/messages/feedback/answer logs |
| `GITA_DB_PATH` | `data/gita.sqlite` | verse database (read-only). The search module also reads `GITA_DB`; deployment sets both |
| `GITA_ISSUES_PATH` | `data/issues.jsonl` | where `report_data_issue` appends (must be writable; `/data/issues.jsonl` in Docker) |
| `RATE_LIMIT_PER_DAY` | `30` | questions per user per UTC day |
| `PIPELINE_TIMEOUT_S` | `120` | max seconds per answer |
| `HISTORY_TURNS` | `10` | prior turns passed to the pipeline |
| `GITA_AGENT_BACKEND` | `api` | `api` (Anthropic SDK), `cli` (Claude Code CLI; local dev/eval only) or `fake` (FakePipeline; UI tests) |
| `GITA_AGENT_MODEL` | `claude-opus-5-5` | agent model |
| `GITA_AGENT_EFFORT` / `GITA_DIRECT_EFFORT` | `medium` / `low` | effort for the agent / the direct-lookup call |
| `GITA_REWRITE` | `1` | LLM query rewriting in hybrid_search |
| `PIPELINE_RETRIES` | `1` | agent retries after a failed validation |
| `GITA_AGENT_MAX_TOKENS` | `16000` | max output tokens per model call |
| `LOG_LEVEL` | `INFO` | |
| `CORS_ORIGINS` | empty | comma-separated; empty = no CORS headers |
| `PORT` | `8000` | uvicorn port inside the container |

- App: `server/gita_server/app.py` exposes `app` and `create_app(settings=None, pipeline=None)`.
  Run locally with `PYTHONPATH=src:server uvicorn gita_server.app:app --port 8000`.
- The users DB is a separate SQLite file (WAL mode). The verse DB is opened read-only.
- Rate limit: count of `POST /v1/ask` that passed validation, per user, per UTC calendar day.
  `resets_at` = next 00:00 UTC.
- Per-answer log (JSON line on stdout, logger `gita.answers`, and a row in the users DB table
  `answer_logs`): `request_id, user_id, conversation_id, message_id, language, started_at,
  seconds, model, tokens {input, output, cache_read, cache_creation}, cost_usd, tool_calls
  [names], tool_rounds, direct_lookup, attempts, redacted, cited, outcome (ok|error code)`.
  Feedback is written to the same row (`feedback_rating`, `feedback_comment`) when it arrives.
- The server stores the assistant message's `answer_placeholder` (from `Done`) for memory and
  the rendered `answer` for display.

---

## 9. Server ↔ pipeline boundary (Python)

Defined in `src/pipeline/interface.py` (written by main; both slices import it). The server
never imports anything else from `src/` except `pipeline.create_pipeline` and these types.

```python
from pipeline.interface import (AnswerPipeline, AnswerRequest, Profile, Turn,
    Status, TextDelta, VerseCardEvent, Done, PipelineError, PipelineEvent)
from pipeline import create_pipeline   # implemented by the pipeline slice

pipe: AnswerPipeline = create_pipeline()          # reads env (section 8)
for ev in pipe.stream(AnswerRequest(question=..., profile=Profile(language="ta", ...),
                                    history=[Turn(question=..., answer_placeholder=...)])):
    ...   # Status | TextDelta | VerseCardEvent | Done | PipelineError
```

- `stream()` is a synchronous generator; the server runs it in a worker thread and forwards
  events to SSE as they come. It yields `Status` events while working, then the answer
  (`TextDelta` / `VerseCardEvent` in order), then exactly one `Done` or one `PipelineError`
  as the last event. It never raises for model/tool/validation problems; it yields
  `PipelineError(code, message, internal)` instead (`internal` is for the log only, never sent
  to the app). A raise from `stream()` is a bug; the server turns it into
  `error {code: "pipeline_failed"}`.
- `history`: oldest first, at most `HISTORY_TURNS` turns, each a past question and the
  `answer_placeholder` the pipeline returned for it (failed turns are skipped).
- `Done.answer_placeholder`: the validated answer with placeholders (stored for memory).
  `Done.blocks`: list of `AnswerBlock` dicts (section 4.4). `Done.cited`: verse ids.
  `Done.text`: plain-text rendering of the answer for read-aloud (no Markdown symbols;
  verse cards contribute their meaning line and the verse id, not the Sanskrit).
  `Done.metrics`: dict with at least `language, seconds, model, tokens {input, output,
  cache_read, cache_creation}, cost_usd, tool_calls (list of tool names), tool_rounds,
  direct_lookup, attempts, redacted`.
- Optional `ready() -> bool`: a cheap configuration check without network calls (API key set,
  CLI binary present). When it returns False the server answers `503 service_unavailable`
  before the stream opens and does not count the question (section 4.5).
- Thread safety: one `AnswerPipeline` instance serves concurrent requests (each `stream()`
  call is independent).
- `pipeline.fake.FakePipeline` (pipeline slice; the server slice may write its own in
  `server/tests/` until then) yields a fixed, contract-valid answer without network calls.

---

## 10. Android app config

- Backend URL in exactly one file: `android/app/src/main/assets/config.json` →
  `{"api_base_url": "https://gita.example.com", "debug_api_base_url": "http://10.0.2.2:8000"}`.
  Release builds use `api_base_url` (HTTPS only); debug builds use `debug_api_base_url`, which may point at the emulator's host:
  `http://10.0.2.2` (port 80) for the local Docker stack (the backend port is not published), or
  `http://10.0.2.2:8000` for uvicorn run directly. Cleartext is allowed only in debug builds.
- Build-time override: the Gradle setting `gitaServerUrl` (`-P`, `android/local.properties` or env
  `GITA_SERVER_URL`), when set, replaces both URLs for that build; unset, `config.json` decides.
- The app sends `Accept: text/event-stream` on `/v1/ask` and `Accept-Language: <profile language>`
  (informational only).
- Error handling per section 3.1 / 5 codes, plus client-side: no internet, timeout, mic
  permission denied, TTS voice missing.

---

## Changelog

- 1.1: 405 row in 3.1; fractional seconds allowed in timestamps; 503 position in the `/v1/ask`
  check order; request schemas accept unknown properties (section 3 already said they are
  ignored); env vars `GITA_ISSUES_PATH`, `GITA_DB`, effort/retry/max-token settings and backend
  `fake`; meaning line of a range goes on its last card; emulator URL for the Docker stack;
  optional `debug_api_base_url` in the app config; `Error.details` and `Health.checks` are free-form objects.
