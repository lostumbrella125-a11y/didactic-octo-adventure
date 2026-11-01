"""Validate docs/schemas/examples against contract.schema.json, and parse sse_stream.txt.
    python3 docs/schemas/check_examples.py      (needs jsonschema)
Also importable: `validate(def_name, obj)` and `parse_sse(text)` for slice tests."""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

HERE = Path(__file__).resolve().parent
SCHEMA = json.loads((HERE / "contract.schema.json").read_text())
EVENT_DEFS = {
    "meta": "SseMeta",
    "status": "SseStatus",
    "text": "SseText",
    "verse": "SseVerse",
    "done": "SseDone",
    "error": "SseError",
}


def validator(name):
    return Draft202012Validator({"$ref": f"#/$defs/{name}", "$defs": SCHEMA["$defs"]}, format_checker=FormatChecker())


def validate(name, obj):
    errs = sorted(validator(name).iter_errors(obj), key=lambda e: list(e.path))
    if errs:
        raise ValueError(f"{name}: " + "; ".join(f"{list(e.path)}: {e.message}" for e in errs[:5]))


def parse_sse(text):
    """-> list of (event, data_dict). Ignores comments/ids."""
    out = []
    for frame in text.replace("\r\n", "\n").split("\n\n"):
        ev, data = None, []
        for line in frame.split("\n"):
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].lstrip())
        if ev:
            out.append((ev, json.loads("\n".join(data))))
    return out


def check_stream(events):
    """Contract section 5 ordering + per-event schema."""
    names = [e for e, _ in events]
    assert names and names[0] == "meta", "first event must be meta"
    assert names[-1] in ("done", "error") and sum(n in ("done", "error") for n in names) == 1, (
        "exactly one done|error, last"
    )
    seen_answer = False
    for e, d in events:
        validate(EVENT_DEFS[e], d)
        if e in ("text", "verse"):
            seen_answer = True
        if e == "status":
            assert not seen_answer, "status after answer started"
    assert names.count("meta") == 1


if __name__ == "__main__":
    n = 0
    for p in sorted((HERE / "examples").glob("*.json")):
        validate(p.stem, json.loads(p.read_text()))
        n += 1
    check_stream(parse_sse((HERE / "examples" / "sse_stream.txt").read_text()))
    print(f"OK: {n} examples + sse_stream.txt valid")
    sys.exit(0)
