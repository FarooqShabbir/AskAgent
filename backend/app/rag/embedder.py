"""Lazily loaded sentence-transformers model (shared by indexing and search)."""

from __future__ import annotations

from functools import lru_cache

from .. import config


@lru_cache(maxsize=1)
def embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(config.EMBED_MODEL, device="cpu")


def tokenizer():
    return embedder().tokenizer
