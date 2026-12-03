"""Chunk all ingested documents and save/load chunks as JSON Lines."""
from __future__ import annotations

import json
from pathlib import Path

from healthcare_rag import config
from healthcare_rag.ingestion import Document

from .chunker import Chunk, Chunker
from .tokenizer import get_token_counter


def default_chunker() -> Chunker:
    return Chunker(
        count_tokens=get_token_counter(config.EMBEDDING_MODEL),
        max_tokens=config.CHUNK_MAX_TOKENS,
        overlap_tokens=config.CHUNK_OVERLAP_TOKENS,
        min_tokens=config.CHUNK_MIN_TOKENS,
    )


def chunk_documents(documents: list[Document], chunker: Chunker) -> list[Chunk]:
    chunks: list[Chunk] = []
    for document in documents:
        chunks.extend(chunker.chunk(document))
    return chunks


def save_chunks(chunks: list[Chunk], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")


def load_chunks(path: Path = config.CHUNKS_PATH) -> list[Chunk]:
    with path.open(encoding="utf-8") as f:
        return [Chunk.from_dict(json.loads(line)) for line in f if line.strip()]
