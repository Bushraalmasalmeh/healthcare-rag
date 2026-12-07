"""Two-stage retrieval: dense vector search, then cross-encoder re-ranking, then a relevance cut-off.

Why two stages: vector search compares the question and passage *separately* (fast, good recall);
the re-ranker reads them *together* (slower, more precise ordering). We only re-rank the top
candidates, so it stays fast. The cut-off is what lets the assistant say "I don't know" instead
of answering from barely related text.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from healthcare_rag import config
from healthcare_rag.indexing import Embedder, VectorStore, embedding_text

from .reranker import Reranker


@dataclass
class RetrievedChunk:
    chunk_id: str
    text: str
    metadata: dict[str, Any]
    dense_score: float                  # cosine similarity from vector search
    rerank_score: float | None = None   # re-ranker relevance (0..1) when re-ranking is on

    @property
    def score(self) -> float:
        return self.rerank_score if self.rerank_score is not None else self.dense_score

    @property
    def citation(self) -> str:
        m = self.metadata
        pages = m["page_start"] if m["page_start"] == m["page_end"] else f'{m["page_start"]}-{m["page_end"]}'
        return f'{m["source"]}, p. {pages}'


@dataclass
class RetrievalResult:
    query: str
    chunks: list[RetrievedChunk]           # relevant chunks, best first (may be empty)
    rejected: list[RetrievedChunk] = field(default_factory=list)   # candidates below the cut-off
    reranked: bool = False
    min_score: float = 0.0

    @property
    def found(self) -> bool:
        return bool(self.chunks)

    @property
    def best_score(self) -> float | None:
        ranked = self.chunks or self.rejected
        return ranked[0].score if ranked else None


def build_where(language: str | None = None, doc_ids: list[str] | None = None) -> dict | None:
    """Chroma metadata filter. language="ar" also matches mixed Arabic/English chunks."""
    conditions = []
    if language:
        conditions.append({"language": {"$in": [language, "mixed"]}})
    if doc_ids:
        conditions.append({"doc_id": {"$in": list(doc_ids)}})
    if not conditions:
        return None
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


class Retriever:
    def __init__(self, store: VectorStore, embedder: Embedder, reranker: Reranker | None = None,
                 top_k: int = config.RETRIEVAL_TOP_K, candidate_k: int = config.RETRIEVAL_CANDIDATE_K,
                 min_score: float | None = None):
        if top_k < 1 or candidate_k < top_k:
            raise ValueError("need top_k >= 1 and candidate_k >= top_k")
        self.store = store
        self.embedder = embedder
        self.reranker = reranker
        self.top_k = top_k
        self.candidate_k = candidate_k
        if min_score is None:
            min_score = config.RERANK_MIN_SCORE if reranker else config.DENSE_MIN_SCORE
        self.min_score = min_score

    def warm_up(self) -> None:
        """Run the embedding model and re-ranker once: the first GPU call takes ~3 s of setup,
        which would otherwise land on the first user's question."""
        self.embedder.embed_query("warm up")
        if self.reranker:
            self.reranker.score("warm up", ["warm up passage"])

    def retrieve(self, query: str, top_k: int | None = None, language: str | None = None,
                 doc_ids: list[str] | None = None, owner: int | None = None) -> RetrievalResult:
        """owner: a user id. Their private files are searched as well as the shared documents.
        Without it (scripts, the API key, the Streamlit chat) only shared documents are searched."""
        query = query.strip()
        if not query:
            raise ValueError("query is empty")
        top_k = top_k or self.top_k
        n_candidates = max(self.candidate_k, top_k) if self.reranker else top_k

        hits = self.store.search(query, self.embedder, k=n_candidates, where=build_where(language, doc_ids))
        if owner is not None:
            hits += self.store.search_private(query, self.embedder, owner, k=n_candidates,
                                              where=build_where(language, doc_ids))
        candidates = [RetrievedChunk(h.chunk_id, h.text, h.metadata, h.score) for h in hits]

        if self.reranker and candidates:
            passages = [embedding_text(c.metadata["title"], c.text) for c in candidates]
            for chunk, score in zip(candidates, self.reranker.score(query, passages)):
                chunk.rerank_score = score
        candidates.sort(key=lambda c: c.score, reverse=True)

        relevant = [c for c in candidates if c.score >= self.min_score]
        return RetrievalResult(
            query=query,
            chunks=relevant[:top_k],
            rejected=[c for c in candidates if c.score < self.min_score],
            reranked=self.reranker is not None,
            min_score=self.min_score,
        )
