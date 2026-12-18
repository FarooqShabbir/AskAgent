"""Chunk the corpus, embed with all-MiniLM-L6-v2 and build a FAISS index.

Chunking is token-based with the embedding model's own tokenizer: windows of
CHUNK_TOKENS word pieces sliding by (CHUNK_TOKENS - CHUNK_OVERLAP), snapped to
whitespace so words are never split. Each chunk records the PDF page it starts on.

Usage:  python -m app.rag.ingest      (from backend/)
"""

from __future__ import annotations

import json
import re
import sys

import faiss
import numpy as np

from .. import config
from .embedder import embedder, tokenizer

PAGE_RE = re.compile(r"\[Page (\d+)\]")


def _page_at(text: str, pos: int) -> int | None:
    last = None
    for m in PAGE_RE.finditer(text, 0, pos + 1):
        last = int(m.group(1))
    if last is None:
        m = PAGE_RE.search(text, pos)  # chunk starts before the first marker
        return int(m.group(1)) if m else None
    return last


def chunk_document(doc: dict) -> list[dict]:
    text = doc["text"]
    tok = tokenizer()
    enc = tok(text, add_special_tokens=False, return_offsets_mapping=True, verbose=False)
    offsets = enc["offset_mapping"]
    n = len(offsets)
    size, stride = config.CHUNK_TOKENS, config.CHUNK_TOKENS - config.CHUNK_OVERLAP
    chunks = []
    start_tok = 0
    while start_tok < n:
        end_tok = min(start_tok + size, n)
        start_char = offsets[start_tok][0]
        end_char = offsets[end_tok - 1][1]
        # Snap the end to the next whitespace so the last word stays whole.
        ws = re.search(r"\s", text[end_char:end_char + 40])
        if ws and end_tok < n:
            end_char += ws.start()
        body = text[start_char:end_char].strip()
        body_clean = PAGE_RE.sub("", body).strip()
        if len(body_clean) >= 40:
            chunks.append(
                {
                    "chunk_id": f"{doc['doc_id']}#{len(chunks)}",
                    "doc_id": doc["doc_id"],
                    "title": doc["title"],
                    "source": doc["source"],
                    "date": doc["date"],
                    "category": doc["category"],
                    "page": _page_at(text, start_char) if doc.get("kind") == "pdf" else None,
                    "text": re.sub(r"\s*\n\s*", "\n", body_clean),
                }
            )
        if end_tok == n:
            break
        start_tok += stride
    return chunks


def build_index() -> None:
    docs = [json.loads(p.read_text()) for p in sorted(config.CORPUS_DIR.glob("*.json")) if p.name != "manifest.json"]
    if not docs:
        sys.exit("No corpus found. Run `python -m scripts.collect_corpus` first.")
    chunks: list[dict] = []
    for doc in docs:
        chunks.extend(chunk_document(doc))
    # The title is prepended for embedding only; it helps short queries match the right document.
    texts = [f"{c['title']}\n{c['text']}" for c in chunks]
    vectors = embedder().encode(texts, batch_size=64, show_progress_bar=True, normalize_embeddings=True)
    vectors = np.asarray(vectors, dtype="float32")
    index = faiss.IndexFlatIP(vectors.shape[1])  # cosine similarity on normalised vectors
    index.add(vectors)

    config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(config.INDEX_DIR / "faiss.index"))
    with open(config.INDEX_DIR / "chunks.jsonl", "w") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    stats = {
        "documents": len(docs),
        "chunks": len(chunks),
        "embed_model": config.EMBED_MODEL,
        "chunk_tokens": config.CHUNK_TOKENS,
        "chunk_overlap": config.CHUNK_OVERLAP,
        "dim": int(vectors.shape[1]),
    }
    (config.INDEX_DIR / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    build_index()
