"""Ask the Gita agent a question.

    PYTHONPATH=src python3 -m agent "How do I deal with anger?"
    echo "What is 2.47 about?" | PYTHONPATH=src python3 -m agent
    PYTHONPATH=src python3 -m agent --render-only answer.md   # skip the agent: validate + render a file
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from .runner import answer


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m agent", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question", nargs="?", help="the question (read from stdin if omitted)")
    ap.add_argument("--model", help="model for the agent (default: $GITA_AGENT_MODEL or claude-opus-5-5)")
    ap.add_argument("--retries", type=int, default=1, help="agent retries after a failed check (default 1)")
    ap.add_argument("--log-file", help="append a JSON line with every attempt, issue and render event")
    ap.add_argument("--render-only", metavar="FILE",
                    help="treat FILE as the agent's answer: validate and render it, no agent call")
    ap.add_argument("-v", "--verbose", action="store_true", help="log checks and render events to stderr")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(name)s: %(message)s", stream=sys.stderr)

    if args.render_only:
        with open(args.render_only, encoding="utf-8") as f:
            raw = f.read()
        question = f"(render-only: {args.render_only})"
        agent = lambda _prompt: raw  # noqa: E731
        retries = 0
    else:
        question = args.question if args.question is not None else sys.stdin.read().strip()
        if not question:
            ap.error("no question given")
        from .claude_cli import DEFAULT_MODEL, ClaudeCLIAgent
        agent = ClaudeCLIAgent(model=args.model or DEFAULT_MODEL)
        retries = args.retries

    res = answer(question, agent=agent, retries=retries)
    if args.log_file:
        with open(args.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(res.log_record(), ensure_ascii=False) + "\n")
    sys.stdout.write(res.final)
    return 0


if __name__ == "__main__":
    sys.exit(main())
