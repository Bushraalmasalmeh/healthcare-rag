"""Chat model client for Ollama (local)."""
from __future__ import annotations

from typing import Iterator, Protocol

from healthcare_rag import config


class ChatModel(Protocol):
    model_name: str

    def stream(self, messages: list[dict]) -> Iterator[str]:
        """Yield the answer text piece by piece."""
        ...


class OllamaChatModel:
    def __init__(self, model_name: str = config.LLM_MODEL, host: str = config.OLLAMA_HOST,
                 temperature: float = config.LLM_TEMPERATURE, num_ctx: int = config.LLM_NUM_CTX,
                 max_tokens: int = config.LLM_MAX_ANSWER_TOKENS, keep_alive: str = config.LLM_KEEP_ALIVE):
        import ollama

        self.client = ollama.Client(host=host)
        self.model_name = model_name
        self.keep_alive = keep_alive
        # fixed seed: the same question with the same sources gives the same answer (reproducible evaluation)
        self.options = {"temperature": temperature, "num_ctx": num_ctx, "num_predict": max_tokens,
                        "seed": config.LLM_SEED}

    def stream(self, messages: list[dict]) -> Iterator[str]:
        for part in self.client.chat(model=self.model_name, messages=messages, stream=True,
                                     options=self.options, keep_alive=self.keep_alive):
            text = part.message.content
            if text:
                yield text

    def warm_up(self) -> None:
        """Load the model into GPU memory so the first real question is fast."""
        self.client.chat(model=self.model_name, messages=[{"role": "user", "content": "hi"}],
                         options={**self.options, "num_predict": 1}, keep_alive=self.keep_alive)
