# Eval run 2026-11-01 (r2): re-run with all fixes

Results: `../run-2026-11-01-r2.json`. Named `-r2` because `run-2026-11-01` (the first run, same date)
already exists; this run is compared against it. **Not scored** in this commit.

- **Code:** none of the fix PRs are merged into the default branch yet, so the run used a local merge of
  PR #8 (verse-text fixes, on PR #1's data), PR #3 (search tools), PR #6 (reference routing, speaker/chapter
  filters, query rewriting), PR #7 (placeholder agent, validator, renderer) and PR #2 (questions). The only
  conflicts were `data/gita.sqlite` (took #8's corrected file, then rebuilt the index) and README sections
  (kept both). Commit hashes are under `commits` in the results file.
- **Index:** `python3 -m gita_search.index` rebuilt `verses_fts` and `verse_embeddings` from the corrected
  `data/gita.sqlite` (validate.py: all checks pass).
- **Run A** (`run_a.py`): `GitaSearch().hybrid_search(question, limit=10)` for all 50 questions, with
  `rewrite=False` and `rewrite=True`. The rewriter is `cli_rewriter.py`: the same model, system prompt,
  JSON schema and effort as `ClaudeRewriter`, called through the `claude` CLI because the container had no
  `ANTHROPIC_API_KEY`. Raw output: `run_a_raw.json`.
- **Run B** (`run_b.py`): `agent.runner.answer(question, retries=1)` unchanged — agent → validator → one
  retry with feedback if needed → renderer. Each agent attempt is a fresh `claude -p` process with only the
  gita MCP server and `agent/prompt.py`'s system prompt (ClaudeCLIAgent's command, with stream-json so tool
  calls are recorded). Per question the results keep each attempt's raw output (with placeholders), its
  validator issues, the tool calls, and the final rendered answer. Transcripts: `run_b_transcripts.tar.gz`.
- `build.py` assembles the results file. The `eval-key` branch was not fetched or read during the run.
