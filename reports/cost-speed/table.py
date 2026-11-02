#!/usr/bin/env python3
"""Per-answer Markdown table from profile-A1.json (pasted into eval/cost-speed-profile.md)."""
import json
from pathlib import Path

p = json.loads((Path(__file__).resolve().parent / "profile-A1.json").read_text())["answers"]
print("| Q | Path | Model rounds | Tool rounds | Tool calls (read / search) | Rewrites | Retries "
      "| Input | Output (final turn) | Cache read | Cache write | Words | Cost |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in p:
    reads = r["tools"].get("get_range", 0) + r["tools"].get("get_verse", 0)
    srch = sum(v for k, v in r["tools"].items() if k.endswith("search"))
    t = r["tokens"]
    print(f"| {r['id']} | {'direct' if r['direct'] else 'agent'} | {r['model_rounds']} | {r['tool_rounds']} "
          f"| {r['tool_calls']} ({reads} / {srch}) | {r['rewrites']} | {r['retries']} | {t['input']} "
          f"| {t['output']:,} ({r['final_output']:,}) | {t['cache_read']:,} | {t['cache_creation']:,} "
          f"| {r['answer_words']} | ${r['cost_total']:.4f} |")
