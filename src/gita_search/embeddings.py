"""Local embedding model (no API key). Uses fastembed's ONNX build of BAAI/bge-small-en-v1.5."""

from __future__ import annotations

import os

import numpy as np

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIM = 384

# fastembed's default cache is under /tmp, which is wiped on reboot; keep the model somewhere stable.
CACHE_DIR = os.environ.get(
    "GITA_MODEL_CACHE", os.path.join(os.path.expanduser("~"), ".cache", "gita-search", "fastembed")
)

_model = None


def _get_model():
    global _model
    if _model is None:
        try:
            from fastembed import TextEmbedding
        except ImportError as e:  # pragma: no cover - depends on environment
            raise RuntimeError(
                "fastembed is not installed; run `pip install -r requirements.txt`"
            ) from e
        try:
            _model = TextEmbedding(MODEL_NAME, cache_dir=CACHE_DIR)
        except Exception as e:  # pragma: no cover - depends on network / cache
            raise RuntimeError(
                f"could not load embedding model {MODEL_NAME} (cache: {CACHE_DIR}). The first run "
                f"downloads it (~130 MB) from Hugging Face; check network access. Cause: {e}"
            ) from e
    return _model


def embed_passages(texts: list[str]) -> np.ndarray:
    """Unit-normalised float32 vectors, one row per text."""
    vecs = np.array(list(_get_model().passage_embed(texts)), dtype=np.float32)
    return _normalise(vecs)


def embed_query(text: str) -> np.ndarray:
    """Unit-normalised float32 vector for a search query (bge query instruction applied)."""
    vec = np.array(list(_get_model().query_embed([text]))[0], dtype=np.float32)
    return _normalise(vec[None, :])[0]


def _normalise(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms
