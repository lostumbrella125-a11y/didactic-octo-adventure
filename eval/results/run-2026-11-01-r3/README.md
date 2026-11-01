# Eval run 2026-11-01 (r3): after the cleanup

Results: `../run-2026-11-01-r3.json`. Scores: `../../scores/scores-2026-11-01-r3.json`.
Dashboard: `reports/eval-dashboard-2026-11-01-r3.html` (compared with r2).

- **Code:** branch `claude/nice-ptolemy-78pg3l`, on top of PR #9 (`claude/sleepy-fermat-6e5bad`, which merges
  PRs #1–#8). New in this run: verse-text fixes (`data/FIXES.md`, second pass), the `report_data_issue` tool and
  the rule that answers never mention stored-text problems (plus the validator check for it), query rewriting on
  by default, at most 8 tool rounds per agent attempt with a forced final answer, the coverage instructions in
  the agent prompt, and per-answer metrics. Search index rebuilt from the corrected `data/gita.sqlite`
  (`validate.py`: all checks pass). The `eval-key` branch was not read during the run.
- **Run A** (`run_a.py`): `GitaSearch().hybrid_search(question, limit=10)` for all 50 questions with query
  rewriting **on** (the default; this is what is scored), and with `rewrite=False` for comparison. The rewriter
  is `gita_search.rewrite.default_rewriter()`, here `CLIRewriter` (the container has no `ANTHROPIC_API_KEY`).
  Rewrites are generated afresh, so they differ from r2's (the model is not deterministic).
- **Run B** (`run_b.py`): `agent.runner.answer(question, agent=ClaudeCLIAgent(...), retries=1)`, unchanged code.
  The agent's search tools rewrite queries (on by default). Per question the results keep each attempt's raw
  output, validator issues, tool calls, the runner's metrics (tool calls/rounds, time, tokens, estimated cost
  including query rewriting) and the final rendered answer. Data-issue reports the agent filed are in
  `issues.jsonl` (and in the results file under `data_issue_reports`). Transcripts: `run_b_transcripts.tar.gz`.
- `build.py` assembles the results file. `run_b.answer` is the pre-render text (placeholders), redacted exactly
  as the runner does, so `eval/score.py` scores it directly.

## Scoring

```
git show origin/eval-key:eval/answer_key.json > /tmp/answer_key.json   # read only; never merge eval-key
python3 eval/score.py --run eval/results/run-2026-11-01-r3.json --key /tmp/answer_key.json \
    --key-label "origin/eval-key:eval/answer_key.json @ d100d17" --out eval/scores/scores-2026-11-01-r3.json
python3 eval/dashboard.py eval/scores/scores-2026-11-01-r3.json reports/eval-dashboard-2026-11-01-r3.html \
    eval/scores/scores-2026-11-01-r2-rescored.json
```

The baseline is r2 re-scored with the same `score.py` (`scores-2026-11-01-r2-rescored.json`): the scorer now
judges the headline Run A with rewriting on, and r2 has both variants, so its headline Run A changes from
57.8% to 86.7% hit@5; its Run B numbers are unchanged. r2's time and cost come from its results file
(`wall_s`, `cost_usd`; r2's agent ran with rewriting off in its tools).

## First pass (discarded)

The first Run B pass of r3 (same code, before one prompt change) dropped citation precision from 90% to 70%:
the new instruction to read neighbouring verses made the agent also *cite* them, as extra verse cards or
verse numbers in its prose (e.g. "BG 2.22" answered with 2.20–2.25). The prompt now says neighbouring verses are
for the agent's understanding, not for the answer, and a question about one verse shows only that verse. Run B
was then re-run in full; the results here are that second pass. Run A was not affected and was not re-run.
First-pass headline numbers, for the record: citation precision 70.4%, must_have recall 97.8%, 16 failed
questions, 0 grounding failures, 0 answers mentioning stored text, $0.132 / 19.8 s per answer on average.
