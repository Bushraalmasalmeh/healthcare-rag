"""Grounded answer generation with citations via the local Ollama LLM."""
from .answerer import Answer, RAGAnswerer, check_citations, is_refusal
from .llm import ChatModel, OllamaChatModel
from .prompts import DISCLAIMER, I_DONT_KNOW, SYSTEM_PROMPT, build_messages, question_language


def build_answerer(use_reranker: bool | None = None) -> RAGAnswerer:
    """The configured pipeline: retriever (bge-m3 + re-ranker + ChromaDB) and the Ollama model."""
    from healthcare_rag import config
    from healthcare_rag.retrieval import build_retriever

    retriever = build_retriever(config.USE_RERANKER if use_reranker is None else use_reranker)
    return RAGAnswerer(retriever, OllamaChatModel())


__all__ = ["Answer", "ChatModel", "DISCLAIMER", "I_DONT_KNOW", "OllamaChatModel", "RAGAnswerer",
           "SYSTEM_PROMPT", "build_answerer", "build_messages", "check_citations", "is_refusal",
           "question_language"]
