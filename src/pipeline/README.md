# Answer pipeline (`src/pipeline`)

Implements `pipeline.interface.AnswerPipeline` (docs/CONTRACT.md sections 2, 5-7, 9).

```python
from pipeline import create_pipeline
from pipeline.interface import AnswerRequest, Profile, Turn
pipe = create_pipeline()   # env; or create_pipeline({"backend": "cli", "timeout_s": 600})
for ev in pipe.stream(AnswerRequest("How do I deal with anger?", Profile(language="ta"), history=[])):
    ...                    # Status* -> TextDelta / VerseCardEvent ... -> Done | PipelineError
```

| Env | Default | |
|---|---|---|
| `GITA_AGENT_BACKEND` | `api` | `api` (Anthropic SDK, production), `cli` (Claude Code CLI + MCP, local dev/eval), `fake` (FakePipeline) |
| `ANTHROPIC_API_KEY` | | api backend; missing -> `service_unavailable` on the first request (create_pipeline never fails for it) |
| `GITA_AGENT_MODEL` | `claude-opus-5-5` | agent and direct-lookup model; also the query-rewrite model for `api` |
| `GITA_DIRECT_MODEL` | (= `GITA_AGENT_MODEL`) | direct-lookup model only |
| `GITA_REWRITE_MODEL` | `claude-opus-5-5` | query-rewrite model for `cli` (read by the MCP server; the `api` backend uses `GITA_AGENT_MODEL`) |
| `GITA_DB_PATH` (or `GITA_DB`) | `data/gita.sqlite` | verse database |
| `PIPELINE_TIMEOUT_S` | `120` | per answer; the cli backend needs more (live tests use 600) |
| `HISTORY_TURNS` | `10` | prior turns used |
| `GITA_AGENT_EFFORT` / `GITA_DIRECT_EFFORT` | `medium` / `low` | `output_config.effort` for the agent / the direct-lookup call |
| `GITA_REWRITE` | on | LLM query rewriting inside `hybrid_search` (`0` to turn off) |
| `PIPELINE_RETRIES` | `1` | validator retries before redaction |
| `GITA_AGENT_MAX_TOKENS`, `GITA_CLAUDE_BIN` | `16000`, `claude` | |

Flow per request (`core.GitaPipeline`, one worker thread per request, queue with the deadline):
`understanding` -> direct lookup (`direct.py`) or agent (`api_backend.py` / `cli_backend.py`) with
`searching` / `reading <id>` / `writing` -> `checking` (language-aware validator, one retry with the
problems, then redaction) -> `answer.py` builds blocks, verse cards, sentence-sized deltas and the
read-aloud text -> `Done` (with metrics: tokens, cost, tool calls, rounds, attempts, ...).

Prompt layout and caching (`prompts.py`): tools (last has `cache_control`) -> `CORE_PROMPT`
(`cache_control`; identical for every user and language) -> per-request block (answer language,
translated headings, `<user_profile>`, length/age guidance; not cached) -> history messages ->
question. A top-level automatic breakpoint caches the growing conversation within the tool loop.

Meaning lines: in the "Relevant verses" part, the agent writes each placeholder on its own line and
one sentence on the next line; that sentence becomes the card's `meaning` (<= 200 chars) and is
not repeated in the text blocks.

Tests: `python3 -m pytest tests/pipeline` (no network). Live: `GITA_AGENT_BACKEND=cli python3 -m
pytest -m live tests/pipeline/test_live.py -s` (api when `ANTHROPIC_API_KEY` is set).
