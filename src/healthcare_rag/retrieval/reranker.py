"""Cross-encoder re-ranker: bge-reranker-v2-m3 (multilingual incl. Arabic, Apache-2.0)."""
from __future__ import annotations

import logging
from typing import Protocol

from healthcare_rag import config

logger = logging.getLogger(__name__)


class Reranker(Protocol):
    model_name: str

    def score(self, query: str, passages: list[str]) -> list[float]:
        """Relevance of each passage to the query, between 0 and 1."""
        ...


class CrossEncoderReranker:
    def __init__(self, model_name: str = config.RERANKER_MODEL, device: str | None = None,
                 max_length: int = 512, batch_size: int = 16):
        import torch
        from sentence_transformers import CrossEncoder

        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        kwargs = {"torch_dtype": torch.float16} if self.device == "cuda" else {}
        self.model = CrossEncoder(model_name, device=self.device, max_length=max_length, model_kwargs=kwargs)
        self.model_name = model_name
        self.batch_size = batch_size
        self._sigmoid = torch.nn.Sigmoid()  # explicit, so scores are always 0..1 regardless of library defaults
        logger.info("Loaded re-ranker %s on %s", model_name, self.device)

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        scores = self.model.predict([(query, p) for p in passages], batch_size=self.batch_size,
                                    activation_fn=self._sigmoid, convert_to_numpy=True,
                                    show_progress_bar=False)
        return [float(s) for s in scores]
