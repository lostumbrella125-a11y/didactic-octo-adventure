"""Run hybrid_search from the command line, with or without query rewriting.

    PYTHONPATH=src python3 -m gita_search.cli "I'm angry at my mom" --rewrite
    PYTHONPATH=src python3 -m gita_search.cli "What does Arjuna ask in chapter 3?" --no-rewrite
"""

from __future__ import annotations

import argparse
import json
import sys

from .core import GitaError, GitaSearch


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("query")
    ap.add_argument("--rewrite", action=argparse.BooleanOptionalAction, default=None,
                    help="rewrite the query with Claude first (default: GITA_REWRITE env var)")
    ap.add_argument("--speaker")
    ap.add_argument("--chapter", type=int)
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--json", action="store_true", help="print full results as JSON")
    args = ap.parse_args(argv)
    gs = GitaSearch()
    try:
        plan = gs.plan(args.query, args.speaker, args.chapter, rewrite=args.rewrite)
        # reuse the plan's rewrites instead of asking the model twice
        fixed = plan["queries"][1:]
        results = gs.hybrid_search(args.query, args.speaker, args.chapter, args.limit,
                                   rewrite=bool(fixed), rewriter=lambda _q: fixed)
    except GitaError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"plan": plan, "results": results}, ensure_ascii=False, indent=1))
        return 0
    print(json.dumps(plan, ensure_ascii=False))
    for r in results:
        v = r["verse"]
        print(f"{r['rank']:>2}  {v['id']:<6} {r['score']:.4f}  {v['speaker']:<8} {v['translation'][:90]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
