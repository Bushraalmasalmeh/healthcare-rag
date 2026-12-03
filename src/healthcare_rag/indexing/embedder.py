"""bge-m3 embeddings via sentence-transformers (local, GPU if available)."""
from __future__ import annotations

import logging
import re
from typing import Protocol

from healthcare_rag import config

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    model_name: str
    dimension: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbedder:
    """Dense embeddings, L2-normalized so cosine similarity = dot product.

    bge-m3 needs no query instruction prefix (unlike bge-*-en-v1.5), so queries and
    documents are encoded the same way.
    """

    def __init__(self, model_name: str = config.EMBEDDING_MODEL, device: str | None = None,
                 batch_size: int = config.EMBEDDING_BATCH_SIZE,
                 max_seq_length: int = config.EMBEDDING_MAX_SEQ_LENGTH):
        import torch
        from sentence_transformers import SentenceTransformer

        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        kwargs = {"torch_dtype": torch.float16} if self.device == "cuda" else {}
        self.model = SentenceTransformer(model_name, device=self.device, model_kwargs=kwargs)
        self.model.max_seq_length = max_seq_length
        self.model_name = model_name
        self.batch_size = batch_size
        self.dimension = self.model.get_embedding_dimension() if hasattr(
            self.model, "get_embedding_dimension") else self.model.get_sentence_embedding_dimension()
        logger.info("Loaded %s on %s (dim=%d)", model_name, self.device, self.dimension)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors = self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                                    convert_to_numpy=True, show_progress_bar=len(texts) > 64)
        return vectors.astype("float32").tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def clean_title(title: str) -> str:
    """'nyc-high-blood-pressure-brochure-ar' -> 'nyc high blood pressure brochure ar'."""
    return re.sub(r"[_\-]+", " ", title).strip()


def embedding_text(title: str, text: str) -> str:
    """What gets embedded: the document title gives each chunk its context."""
    return f"{clean_title(title)}\n\n{text}"
