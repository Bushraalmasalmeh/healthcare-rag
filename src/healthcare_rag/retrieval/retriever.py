"""Hybrid retrieval: vector search plus keyword (BM25) search, then cross-encoder re-ranking,
then a relevance cut-off.

Why hybrid: vector search matches meaning (and works across Arabic/English); keyword search
matches the exact words, numbers and names. Half of the candidates come from each.
Why re-rank: both searches look at the question and passage *separately* (fast, good recall);
the re-ranker reads them *together* (slower, more precise ordering) and puts the two lists on
one scale. We only re-rank the top candidates, so it stays fast. The cut-off is what lets the assistant say "I don't know" instead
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
    dense_score: float                  # cosine similarity from vector search (0 if found by keywords only)
    rerank_score: float | None = None   # re-ranker relevance (0..1) when re-ranking is on
    found_by: str = "vector"            # "vector", "keyword" or "both"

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
                 min_score: float | None = None, relative_min: float | None = None,
                 hybrid: bool | None = None, keyword_k: int = config.KEYWORD_K):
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
        # share of the best score a passage must reach (re-ranker scores only; see config)
        if relative_min is None:
            relative_min = config.RERANK_RELATIVE_MIN if reranker else 0.0
        if not 0.0 <= relative_min <= 1.0:
            raise ValueError("relative_min must be between 0 and 1")
        self.relative_min = relative_min
        # keyword search needs the re-ranker: BM25 scores cannot be compared with cosine similarity
        if hybrid is None:
            hybrid = config.HYBRID_SEARCH
        self.hybrid = bool(hybrid and reranker and keyword_k > 0 and hasattr(store, "keyword_search"))
        self.keyword_k = keyword_k

    def _merge(self, dense: list, keyword: list, n: int) -> list[RetrievedChunk]:
        """At most n candidates: the keyword hits, and the best vector hits in the other places
        (all of them when there are no keyword hits). A passage found by both counts once."""
        cosine = {h.chunk_id: h.score for h in dense}
        keyword = keyword[:max(0, min(self.keyword_k, n - 1))]     # always leave room for a vector hit
        by_keyword = {h.chunk_id for h in keyword}
        picked, seen = [], set()
        for hit in dense[:n - len(keyword)] + keyword + dense[n - len(keyword):]:
            if hit.chunk_id in seen or len(picked) == n:
                continue
            seen.add(hit.chunk_id)
            in_dense = hit.chunk_id in cosine
            found_by = "both" if in_dense and hit.chunk_id in by_keyword else "vector" if in_dense else "keyword"
            picked.append(RetrievedChunk(hit.chunk_id, hit.text, hit.metadata,
                                         cosine.get(hit.chunk_id, 0.0), found_by=found_by))
        return picked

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

        where = build_where(language, doc_ids)
        dense = self.store.search(query, self.embedder, k=n_candidates, where=where)
        keyword = self.store.keyword_search(query, k=self.keyword_k, where=where) if self.hybrid else []
        candidates = self._merge(dense, keyword, n_candidates)
        if owner is not None:      # the same again over this person's private files only
            dense = self.store.search_private(query, self.embedder, owner, k=n_candidates, where=where)
            keyword = (self.store.keyword_search_private(query, owner, k=self.keyword_k, where=where)
                       if self.hybrid else [])
            candidates += self._merge(dense, keyword, n_candidates)

        if self.reranker and candidates:
            passages = [embedding_text(c.metadata["title"], c.text) for c in candidates]
            for chunk, score in zip(candidates, self.reranker.score(query, passages)):
                chunk.rerank_score = score
        candidates.sort(key=lambda c: c.score, reverse=True)

        # the fixed cut-off decides "I don't know"; the relative one only trims weak extras
        floor = self.min_score
        if candidates:
            floor = max(floor, candidates[0].score * self.relative_min)
        relevant = [c for c in candidates if c.score >= floor]
        return RetrievalResult(
            query=query,
            chunks=relevant[:top_k],
            rejected=[c for c in candidates if c.score < floor],
            reranked=self.reranker is not None,
            min_score=self.min_score,
        )
