"""Build the configured retriever (used by the CLI, the generation step and the API)."""
from __future__ import annotations

from healthcare_rag import config
from healthcare_rag.indexing import SentenceTransformerEmbedder, VectorStore

from .reranker import CrossEncoderReranker
from .retriever import Retriever


def build_retriever(use_reranker: bool = config.USE_RERANKER) -> Retriever:
    reranker = CrossEncoderReranker(config.RERANKER_MODEL) if use_reranker else None
    return Retriever(store=VectorStore(), embedder=SentenceTransformerEmbedder(), reranker=reranker)
