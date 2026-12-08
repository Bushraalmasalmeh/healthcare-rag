"""ChromaDB vector store for chunks (persistent, local, cosine distance)."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings

from healthcare_rag import config
from healthcare_rag.chunking import Chunk

from .embedder import Embedder, embedding_text
from .keyword import KeywordIndex

logger = logging.getLogger(__name__)

METADATA_FIELDS = ("doc_id", "source", "title", "language", "page_start", "page_end", "chunk_index", "token_count")


class EmbeddingModelMismatch(RuntimeError):
    """The index was built with a different embedding model than the one configured."""


@dataclass
class SearchHit:
    chunk_id: str
    text: str
    score: float              # cosine similarity in [-1, 1]; higher is more similar
    metadata: dict[str, Any]

    @property
    def citation(self) -> str:
        m = self.metadata
        pages = m["page_start"] if m["page_start"] == m["page_end"] else f'{m["page_start"]}-{m["page_end"]}'
        return f'{m["source"]}, p. {pages}'


class VectorStore:
    def __init__(self, path: Path = config.VECTORSTORE_DIR, collection: str = config.CHROMA_COLLECTION):
        # Telemetry off: nothing about this (healthcare) workload leaves the machine.
        self.client = chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))
        self.collection_name = collection
        self._keyword: tuple[Any, KeywordIndex] | None = None          # shared passages
        self._keyword_private: dict[int, tuple[Any, KeywordIndex]] = {}   # one index per owner

    # ---- writing -----------------------------------------------------------------------
    def rebuild(self, chunks: list[Chunk], embedder: Embedder, batch_size: int = 64) -> int:
        """Replace the whole collection with embeddings of `chunks`. Returns the number indexed."""
        self._keyword = None
        try:
            self.client.delete_collection(self.collection_name)
        except Exception:  # collection did not exist yet (exception type varies across Chroma versions)
            pass
        collection = self.client.create_collection(
            name=self.collection_name,
            configuration={"hnsw": {"space": "cosine"}},
            metadata={"embedding_model": embedder.model_name, "dimension": embedder.dimension},
            embedding_function=None,  # we always pass our own vectors
        )
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start:start + batch_size]
            vectors = embedder.embed_documents([embedding_text(c.title, c.text) for c in batch])
            collection.add(
                ids=[c.chunk_id for c in batch],
                embeddings=vectors,
                documents=[c.text for c in batch],
                metadatas=[{f: getattr(c, f) for f in METADATA_FIELDS} for c in batch],
            )
        return collection.count()

    # ---- reading -----------------------------------------------------------------------
    def _collection(self, embedder: Embedder):
        try:
            collection = self.client.get_collection(self.collection_name, embedding_function=None)
        except Exception as exc:
            raise RuntimeError(
                f"Index '{self.collection_name}' not found. Build it with: python scripts/build_index.py"
            ) from exc
        built_with = (collection.metadata or {}).get("embedding_model")
        if built_with != embedder.model_name:
            raise EmbeddingModelMismatch(
                f"Index was built with '{built_with}' but the configured model is '{embedder.model_name}'. "
                "Rebuild it with: python scripts/build_index.py")
        return collection

    def count(self) -> int:
        try:
            return self.client.get_collection(self.collection_name, embedding_function=None).count()
        except Exception:
            return 0

    def search(self, query: str, embedder: Embedder, k: int = 5,
               where: dict[str, Any] | None = None) -> list[SearchHit]:
        """Top-k chunks by cosine similarity, optionally filtered by metadata (e.g. {"language": "ar"})."""
        collection = self._collection(embedder)
        result = collection.query(
            query_embeddings=[embedder.embed_query(query)],
            n_results=k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        return [
            SearchHit(chunk_id=cid, text=doc, score=1.0 - dist, metadata=meta)
            for cid, doc, meta, dist in zip(result["ids"][0], result["documents"][0],
                                            result["metadatas"][0], result["distances"][0])
        ]

    # ---- keyword search (the other half of hybrid search, see keyword.py) ------------------
    @staticmethod
    def _keyword_hits(index: KeywordIndex, query: str, k: int, where: dict[str, Any] | None) -> list[SearchHit]:
        return [SearchHit(chunk_id=index.ids[i], text=index.texts[i], score=score, metadata=index.metadatas[i])
                for i, score in index.search(query, k, where)]

    def keyword_search(self, query: str, k: int = 5, where: dict[str, Any] | None = None) -> list[SearchHit]:
        """Top-k shared passages by BM25 (score is BM25, not a similarity). Only passages that
        share a word with the query are returned, so this can be empty."""
        try:
            collection = self.client.get_collection(self.collection_name, embedding_function=None)
        except Exception:
            return []
        key = (collection.id, collection.count())      # a rebuild or an added passage changes it
        if self._keyword is None or self._keyword[0] != key:
            got = collection.get(include=["documents", "metadatas"])
            self._keyword = (key, KeywordIndex(got["ids"], got["documents"], got["metadatas"]))
        return self._keyword_hits(self._keyword[1], query, k, where)

    def keyword_search_private(self, query: str, owner: int, k: int = 5,
                               where: dict[str, Any] | None = None) -> list[SearchHit]:
        """BM25 over ONE person's private passages. The index is built only from passages
        fetched with that owner's id, so it cannot contain anyone else's text."""
        owner = int(owner)
        try:
            collection = self.client.get_collection(self._private_name, embedding_function=None)
        except Exception:
            return []
        ids = collection.get(where={"owner": owner}, include=[])["ids"]
        if not ids:
            self._keyword_private.pop(owner, None)
            return []
        key = hash(tuple(sorted(ids)))
        cached = self._keyword_private.get(owner)
        if cached is None or cached[0] != key:
            got = collection.get(where={"owner": owner}, include=["documents", "metadatas"])
            cached = (key, KeywordIndex(got["ids"], got["documents"], got["metadatas"]))
            self._keyword_private[owner] = cached
        return self._keyword_hits(cached[1], query, k, where)

    # ---- private passages (see healthcare_rag/private_docs.py) ----------------------------
    # A separate collection: rebuild() above never touches it, and every passage carries the
    # owner's user id so a search can be limited to one person.
    @property
    def _private_name(self) -> str:
        return f"{self.collection_name}_private"

    def _private(self, embedder: Embedder, create: bool = False):
        try:
            collection = self.client.get_collection(self._private_name, embedding_function=None)
        except Exception:
            if not create:
                return None
            return self.client.create_collection(
                name=self._private_name, configuration={"hnsw": {"space": "cosine"}},
                metadata={"embedding_model": embedder.model_name, "dimension": embedder.dimension},
                embedding_function=None)
        if (collection.metadata or {}).get("embedding_model") != embedder.model_name:
            if create:
                raise EmbeddingModelMismatch("Private files were indexed with a different embedding model.")
            return None
        return collection

    def add_private(self, chunks: list[Chunk], embedder: Embedder, owner: int, batch_size: int = 64) -> int:
        """Index one person's passages. Returns how many were added."""
        collection = self._private(embedder, create=True)
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start:start + batch_size]
            collection.add(
                ids=[f"u{owner}:{c.chunk_id}" for c in batch],
                embeddings=embedder.embed_documents([embedding_text(c.title, c.text) for c in batch]),
                documents=[c.text for c in batch],
                metadatas=[{**{f: getattr(c, f) for f in METADATA_FIELDS}, "owner": int(owner)} for c in batch],
            )
        return len(chunks)

    def search_private(self, query: str, embedder: Embedder, owner: int, k: int = 5,
                       where: dict[str, Any] | None = None) -> list[SearchHit]:
        """Top-k passages from ONE person's private files. Always filtered by owner."""
        collection = self._private(embedder)
        if collection is None or collection.count() == 0:
            return []
        mine = {"owner": int(owner)}
        result = collection.query(
            query_embeddings=[embedder.embed_query(query)], n_results=k,
            where={"$and": [mine, where]} if where else mine,
            include=["documents", "metadatas", "distances"])
        return [SearchHit(chunk_id=cid, text=doc, score=1.0 - dist, metadata=meta)
                for cid, doc, meta, dist in zip(result["ids"][0], result["documents"][0],
                                                result["metadatas"][0], result["distances"][0])]

    def delete_private(self, owner: int, doc_id: str) -> None:
        try:
            collection = self.client.get_collection(self._private_name, embedding_function=None)
        except Exception:
            return
        collection.delete(where={"$and": [{"owner": int(owner)}, {"doc_id": doc_id}]})

    def count_private(self, owner: int) -> int:
        try:
            collection = self.client.get_collection(self._private_name, embedding_function=None)
        except Exception:
            return 0
        return len(collection.get(where={"owner": int(owner)}, include=[])["ids"])
