"""Map run-2026-11-01-r2.json to the fields eval/score.py reads (scoring step only).

- run_b.answer   = the agent's last raw output (with placeholders): the text the renderer rendered
                   (no answer was redacted). score.py checks placeholders and prose in this text.
- run_b.cited_ids = ids the renderer rendered; run_b.retrieved_ids unchanged.
- run_a.top10    = rewrite_off top 10 (headline Run A). run_a.rewrite_off / rewrite_on are kept, so
                   score.py also scores both modes side by side (run_a_rewrite).

    python3 eval/results/run-2026-11-01-r2/score_input.py IN.json OUT.json
"""
import json, sys
run = json.load(open(sys.argv[1]))
for q in run["questions"]:
    q["run_a"]["top10"] = q["run_a"]["rewrite_off"]["top10"]
    q["run_b"]["answer"] = q["run_b"]["attempts"][-1]["raw_output"]
run["settings"]["run_a"]["headline_mode"] = "rewrite_off"
json.dump(run, open(sys.argv[2], "w"), ensure_ascii=False)
