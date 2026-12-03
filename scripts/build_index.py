"""Embed all chunks with bge-m3 and (re)build the ChromaDB index in vectorstore/.

Usage (from the project root, venv activated):
    python scripts/build_index.py

Run scripts/ingest.py and scripts/chunk.py first. The index is rebuilt from scratch each time
(the corpus is small, so this takes seconds and avoids stale or mismatched vectors).
"""
import logging
import sys
import time

from healthcare_rag import config
from healthcare_rag.chunking import load_chunks
from healthcare_rag.indexing import SentenceTransformerEmbedder, VectorStore


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not config.CHUNKS_PATH.exists():
        print(f"No chunks found at {config.CHUNKS_PATH}. Run: python scripts/chunk.py")
        return 1
    chunks = load_chunks(config.CHUNKS_PATH)

    start = time.perf_counter()
    embedder = SentenceTransformerEmbedder()
    load_seconds = time.perf_counter() - start

    start = time.perf_counter()
    count = VectorStore().rebuild(chunks, embedder)
    index_seconds = time.perf_counter() - start

    print(f"\nIndexed {count} chunks into '{config.CHROMA_COLLECTION}' at {config.VECTORSTORE_DIR}")
    print(f"model: {embedder.model_name} on {embedder.device}, dim={embedder.dimension}")
    print(f"model load {load_seconds:.1f}s, embedding + indexing {index_seconds:.1f}s "
          f"({count / max(index_seconds, 1e-6):.0f} chunks/s)")
    return 0 if count == len(chunks) else 1


if __name__ == "__main__":
    sys.exit(main())
