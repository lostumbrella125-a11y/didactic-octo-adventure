"""Every verse id in the answer key (read at test time from origin/eval-key) exists in data/gita.sqlite.

Not skipped when the key can't be read: the test fails and says how to fetch it."""
import json
import subprocess

import ml_helpers as H
import pytest


def read_key():
    try:
        out = subprocess.run(["git", "-C", str(H.ROOT), "show", "origin/eval-key:eval/answer_key.json"],
                             capture_output=True, text=True, timeout=60, check=False)
    except OSError as e:
        pytest.fail(f"cannot run git to read the answer key: {e}")
    if out.returncode != 0:
        pytest.fail("cannot read the answer key with `git show origin/eval-key:eval/answer_key.json` "
                    f"(run `git fetch origin eval-key` first): {out.stderr.strip()}")
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError as e:
        pytest.fail(f"answer key is not valid JSON: {e}")


def test_answer_key_ids_exist_in_db():
    key = read_key()
    questions = json.loads((H.EVAL / "questions.json").read_text())
    assert {k["id"] for k in key} == {q["id"] for q in questions}, "answer key and eval/questions.json differ"
    assert len(key) == 50
    vs = H.verses()
    assert len(vs) == 700
    missing = []
    checked = 0
    for k in key:
        for field in ("must_have", "acceptable"):
            for vid in k.get(field) or []:
                checked += 1
                if vid not in vs:
                    missing.append((k["id"], field, vid))
    assert checked > 0
    assert not missing, f"answer-key verse ids not in data/gita.sqlite: {missing}"


def test_selected_ids_are_in_key():
    key = {k["id"] for k in read_key()}
    sel = json.loads((H.ML / "selection.json").read_text())["ids"]
    assert set(sel) <= key
