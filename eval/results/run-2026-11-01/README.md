# Eval run 2026-11-01

Results: `../run-2026-11-01.json` (both runs, per question). **Not scored.**

- Code: there is no `main` branch, so this run used a merge of PR #3 (search tools, stacked on PR #1's data) and PR #2 (questions) on top of the default branch `claude/nice-gauss-v4ihwi`. The commit hashes are in the results file under `commits`. The `eval-key` branch and the answer key were never fetched or read.
- Run A: `run_a.py` calls `GitaSearch().hybrid_search(question, limit=10)`, the same function the `hybrid_search` MCP tool wraps.
- Run B: `one.sh` starts one fresh `claude -p` process per question. Each process gets only the gita MCP server (`gita-mcp.json`), with built-in tools disabled. The prompt is `instr.txt` followed by the question.
- `build.py` pulls tool calls, retrieved ids, cited ids, answers and quotes out of the stream-json transcripts in `run_b_transcripts.tar.gz`.

The scripts still have the run's scratch paths hard-coded. They are here so the run can be audited; they aren't meant to be run again unchanged.
