"""HTTP API (FastAPI) exposing the RAG pipeline: /ask, /search, /documents, /health."""
from .app import create_app

__all__ = ["create_app"]
