"""FAISS retriever over the chunked corpus."""

from __future__ import annotations

import json
from functools import lru_cache

import faiss
import numpy as np

from .. import config
from .embedder import embedder


@lru_cache(maxsize=1)
def _store():
    index_path = config.INDEX_DIR / "faiss.index"
    if not index_path.exists():
        raise RuntimeError("FAISS index missing. Run `python -m app.rag.ingest` from backend/.")
    index = faiss.read_index(str(index_path))
    chunks = [json.loads(line) for line in open(config.INDEX_DIR / "chunks.jsonl")]
    return index, chunks


def search(query: str, k: int | None = None) -> list[dict]:
    """Top-k chunks for `query`, each with a cosine `score`."""
    k = k or config.TOP_K
    index, chunks = _store()
    vec = embedder().encode([query], normalize_embeddings=True)
    scores, ids = index.search(np.asarray(vec, dtype="float32"), k)
    out = []
    for score, idx in zip(scores[0], ids[0]):
        if idx < 0:
            continue
        c = dict(chunks[idx])
        c["score"] = round(float(score), 4)
        out.append(c)
    return out


def corpus_manifest() -> list[dict]:
    path = config.CORPUS_DIR / "manifest.json"
    return json.loads(path.read_text()) if path.exists() else []


def index_stats() -> dict:
    path = config.INDEX_DIR / "stats.json"
    return json.loads(path.read_text()) if path.exists() else {}
