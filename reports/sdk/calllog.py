"""Scratch: log every model call's usage (per Messages API request) to $GITA_CALL_LOG."""
import json
import os
import threading
import time

from pipeline import usage as _u

_orig = _u.Usage.add
_lock = threading.Lock()
def add(self, model, tokens, cost_usd=None, rewrite=False):
    p = os.environ.get("GITA_CALL_LOG")
    if p:
        with _lock, open(p, "a") as f:
            f.write(json.dumps({"t": time.time(), "model": model, "rewrite": rewrite, "answer": id(self),
                                **{k: int(tokens.get(k, 0)) for k in _u.TOKEN_FIELDS}}) + "\n")
    return _orig(self, model, tokens, cost_usd, rewrite)
_u.Usage.add = add
