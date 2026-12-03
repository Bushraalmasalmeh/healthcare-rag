"""Token counting with the embedding model's own tokenizer, so chunk sizes match what bge-m3 sees."""
from __future__ import annotations

from functools import lru_cache
from typing import Callable

from healthcare_rag import config

TokenCounter = Callable[[str], int]


@lru_cache(maxsize=2)
def get_token_counter(model_name: str = config.EMBEDDING_MODEL) -> TokenCounter:
    from transformers import AutoTokenizer  # imported lazily: tests use a simple counter instead

    tokenizer = AutoTokenizer.from_pretrained(model_name)

    def count(text: str) -> int:
        return len(tokenizer.encode(text, add_special_tokens=False))

    return count


def whitespace_counter(text: str) -> int:
    """Rough counter (1 word = 1 token). For tests and quick experiments only."""
    return len(text.split())
