"""Request and response models of the HTTP API (also shown in the interactive docs at /docs)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000, examples=["What is the A1C goal for people with diabetes?"])
    source_language: Literal["ar", "en"] | None = Field(
        None, description="Only use documents in this language. Leave empty to use all documents.")


class Citation(BaseModel):
    number: int = Field(..., description="The [n] marker used in the answer text")
    source: str = Field(..., description="Document file name")
    pages: str = Field(..., description="Page or page range, e.g. '3' or '3-4'")
    relevance: float = Field(..., description="Relevance of the passage to the question, 0 to 1")
    excerpt: str


class AskResponse(BaseModel):
    question: str
    answer: str = Field(..., description="Answer text with [n] citation markers")
    language: Literal["ar", "en"]
    refused: bool = Field(..., description="True when the documents do not cover the question")
    emergency: bool = Field(..., description="True when the question looks like a medical emergency")
    safety_notice: str | None = Field(None, description="Urgent-care notice to show before the answer")
    citations: list[Citation]
    warnings: list[str]
    disclaimer: str
    seconds: float


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    k: int = Field(5, ge=1, le=20)
    source_language: Literal["ar", "en"] | None = None


class SearchHit(BaseModel):
    source: str
    pages: str
    language: str
    relevance: float
    vector_similarity: float
    text: str


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit] = Field(..., description="Passages above the relevance cut-off, best first")


class DocumentInfo(BaseModel):
    source: str
    title: str
    language: str
    pages: int
    warnings: list[str] = []


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    documents: int
    passages: int
    llm: str
    embedding_model: str
    reranker: str | None
    problems: list[str] = []
