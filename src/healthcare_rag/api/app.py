"""HTTP API for the healthcare assistant (FastAPI).

Start it with:  python scripts/serve_api.py      (or run_api.bat)
Interactive docs: http://127.0.0.1:8000/docs

Design notes
- Models are loaded once at startup and kept in memory.
- Requests that use the GPU are handled one at a time (a lock), so parallel callers queue
  instead of running out of GPU memory.
- Listens on localhost by default. If API_KEY is set in .env, every request except /health must
  send it in the "X-API-Key" header.
"""
from __future__ import annotations

import secrets
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request

from healthcare_rag import config
from healthcare_rag.generation import RAGAnswerer
from healthcare_rag.knowledge_base import list_documents
from healthcare_rag.monitoring import QueryLogger, read_records, summarize

from .schemas import (AskRequest, AskResponse, Citation, DocumentInfo, HealthResponse, SearchHit, SearchRequest,
                      SearchResponse)


def _pages(metadata: dict) -> str:
    start, end = metadata["page_start"], metadata["page_end"]
    return str(start) if start == end else f"{start}-{end}"


def create_app(answerer: RAGAnswerer | None = None, api_key: str | None = None,
               processed_dir=config.DATA_PROCESSED_DIR, logger: QueryLogger | None = None) -> FastAPI:
    """Build the app. Tests pass a ready answerer; normally the real models load at startup."""
    api_key = config.API_KEY if api_key is None else api_key
    logger = logger or QueryLogger()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if answerer is None:
            from healthcare_rag.generation import build_answerer
            app.state.answerer = build_answerer()
            app.state.answerer.warm_up()
        else:
            app.state.answerer = answerer
        app.state.lock = threading.Lock()
        yield

    app = FastAPI(
        title="Healthcare RAG API",
        version="0.1.0",
        description="Answers health questions in Arabic and English using only the indexed documents, "
                    "with citations. Not a substitute for professional medical advice.",
        lifespan=lifespan,
    )

    def require_key(x_api_key: str | None = Header(None, description="Required only if the server sets API_KEY")):
        if api_key and not (x_api_key and secrets.compare_digest(x_api_key, api_key)):
            raise HTTPException(status_code=401, detail="Missing or wrong X-API-Key header.")

    def get_answerer(request: Request) -> RAGAnswerer:
        return request.app.state.answerer

    @app.get("/health", response_model=HealthResponse, tags=["status"])
    def health(request: Request) -> HealthResponse:
        a = get_answerer(request)
        problems = []
        store = getattr(a.retriever, "store", None)
        passages = store.count() if store is not None else 0
        documents = len(list_documents(processed_dir))
        if passages == 0:
            problems.append("The knowledge base is empty: add documents and run scripts/update_index.py.")
        reranker = getattr(a.retriever, "reranker", None)
        return HealthResponse(
            status="ok" if not problems else "degraded", documents=documents, passages=passages,
            llm=getattr(a.llm, "model_name", "unknown"), embedding_model=config.EMBEDDING_MODEL,
            reranker=getattr(reranker, "model_name", None), problems=problems)

    @app.post("/ask", response_model=AskResponse, tags=["questions"], dependencies=[Depends(require_key)])
    def ask(body: AskRequest, request: Request) -> AskResponse:
        """Answer a question from the documents, with numbered citations."""
        a = get_answerer(request)
        with request.app.state.lock:
            try:
                answer = a.answer(body.question, language_filter=body.source_language)
            except Exception as exc:   # most often: Ollama is not running
                raise HTTPException(status_code=503, detail=f"The answer could not be generated: {exc}") from exc
        logger.log(answer, channel="api")
        return AskResponse(
            question=answer.question, answer=answer.text, language=answer.language, refused=answer.refused,
            emergency=answer.emergency, safety_notice=answer.safety_notice,
            citations=[Citation(number=n, source=c.metadata["source"], pages=_pages(c.metadata),
                                relevance=round(c.score, 4), excerpt=c.text) for n, c in answer.cited_sources],
            warnings=[w for w in answer.warnings if not (answer.refused and w.startswith("No passage"))],
            disclaimer=answer.disclaimer, seconds=round(answer.timings.get("total_s", 0.0), 2))

    @app.post("/search", response_model=SearchResponse, tags=["questions"], dependencies=[Depends(require_key)])
    def search(body: SearchRequest, request: Request) -> SearchResponse:
        """Find the most relevant passages without generating an answer."""
        a = get_answerer(request)
        with request.app.state.lock:
            result = a.retriever.retrieve(body.query, top_k=body.k, language=body.source_language)
        return SearchResponse(query=result.query, hits=[
            SearchHit(source=c.metadata["source"], pages=_pages(c.metadata), language=c.metadata.get("language", ""),
                      relevance=round(c.score, 4), vector_similarity=round(c.dense_score, 4), text=c.text)
            for c in result.chunks])

    @app.get("/stats", tags=["status"], dependencies=[Depends(require_key)])
    def stats(days: int | None = None) -> dict:
        """Usage summary from the privacy-safe logs (no question text unless LOG_QUESTIONS=true)."""
        return summarize(read_records(logger.log_dir, days))

    @app.get("/documents", response_model=list[DocumentInfo], tags=["documents"],
             dependencies=[Depends(require_key)])
    def documents() -> list[DocumentInfo]:
        """The documents the assistant answers from."""
        return [DocumentInfo(source=d["source"], title=d["title"], language=d["language"], pages=d["pages"],
                             warnings=d.get("warnings", [])) for d in list_documents(processed_dir)]

    return app
