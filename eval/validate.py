#!/usr/bin/env python3
"""Validate the Gita search eval set.

    python3 eval/validate.py [--gita data/gita.json] [--key eval/answer_key.json]

Always checks eval/questions.json (ids, fields, type mix). If an answer key is
given (it lives only on the `eval-key` branch), also checks that every verse id
in it exists in data/gita.json and that the key matches the questions.
Exits 1 on any error.
"""
import argparse, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_MIX = {"direct_lookup": 10, "topic": 15, "life_situation": 15,
                "speaker_chapter": 5, "not_addressed": 5}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default=ROOT / "eval/questions.json")
    ap.add_argument("--gita", default=ROOT / "data/gita.json")
    ap.add_argument("--key", default=None)
    a = ap.parse_args()
    errs = []

    qs = json.load(open(a.questions))
    ids = [q.get("id") for q in qs]
    for d in [i for i, c in Counter(ids).items() if c > 1]:
        errs.append(f"duplicate question id {d}")
    for q in qs:
        if set(q) != {"id", "question", "type"}:
            errs.append(f"{q.get('id')}: questions.json must have only id/question/type, got {sorted(q)}")
    mix = Counter(q["type"] for q in qs)
    if dict(mix) != EXPECTED_MIX:
        errs.append(f"type mix {dict(mix)} != {EXPECTED_MIX}")

    if a.key:
        verses = {v["id"] for v in json.load(open(a.gita))}
        key = {k["id"]: k for k in json.load(open(a.key))}
        types = {q["id"]: q["type"] for q in qs}
        if set(key) != set(types):
            errs.append(f"key/questions id mismatch: {sorted(set(key) ^ set(types))}")
        n_refs = 0
        for qid, k in key.items():
            must, acc = k.get("must_have"), k.get("acceptable")
            if not isinstance(must, list) or not isinstance(acc, list):
                errs.append(f"{qid}: must_have/acceptable must be lists")
                continue
            if not k.get("reason", "").strip():
                errs.append(f"{qid}: empty reason")
            for vid in must + acc:
                n_refs += 1
                if vid not in verses:
                    errs.append(f"{qid}: verse id {vid} not in {a.gita}")
            if set(must) & set(acc):
                errs.append(f"{qid}: ids in both must_have and acceptable: {sorted(set(must) & set(acc))}")
            if len(set(must + acc)) != len(must + acc):
                errs.append(f"{qid}: duplicate verse ids")
            na = types.get(qid) == "not_addressed"
            if na and (k.get("expected_answer") != "not_addressed" or must):
                errs.append(f"{qid}: not_addressed needs expected_answer='not_addressed' and empty must_have")
            if not na and ("expected_answer" in k or not must):
                errs.append(f"{qid}: answerable question needs non-empty must_have and no expected_answer")
        print(f"answer key: {len(key)} entries, {n_refs} verse refs checked against {len(verses)} verses")

    print(f"questions: {len(qs)} {dict(mix)}")
    for e in errs:
        print("ERROR:", e)
    print("OK" if not errs else f"FAILED ({len(errs)} errors)")
    sys.exit(1 if errs else 0)

if __name__ == "__main__":
    main()
