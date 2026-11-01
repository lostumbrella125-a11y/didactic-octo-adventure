"""Test-wide settings: no live LLM calls. Query rewriting is on by default in the library, so the
tests switch it off for every GitaSearch() they don't configure themselves."""

import os

os.environ["GITA_REWRITE"] = "0"
