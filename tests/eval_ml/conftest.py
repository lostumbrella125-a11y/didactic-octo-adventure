import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# ml_helpers (this folder), langdetect (eval/multilingual), check_examples (docs/schemas), pipeline (src)
for p in (HERE, ROOT / "eval" / "multilingual", ROOT / "docs" / "schemas", ROOT / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
