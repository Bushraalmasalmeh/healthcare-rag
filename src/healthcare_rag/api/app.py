"""HTTP API and web interface for the healthcare assistant (FastAPI).

Start it with:  python scripts/serve_api.py      (or run.bat)
Web interface:    http://127.0.0.1:8000/
Interactive docs: http://127.0.0.1:8000/docs

Design notes
- Models are loaded once at startup and kept in memory.
- Requests that use the GPU are handled one at a time (a lock), so parallel callers queue
  instead of running out of GPU memory.
- Listens on localhost by default. If API_KEY is set in .env, every endpoint except /health and
  the web page itself requires the "X-API-Key" header.
"""
from __future__ import annotations

import json
import queue
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from healthcare_rag import config
from healthcare_rag.generation import Answer, RAGAnswerer
from healthcare_rag.knowledge_base import list_documents, rebuild_knowledge_base, save_upload
from healthcare_rag.private_docs import add_private, list_private, private_file, remove_private
from healthcare_rag.monitoring import QueryLogger, read_records, summarize

from .accounts import COOKIE, Accounts, build_router
from .schemas import MyDocument
from .schemas import (AnswerDetails, AskRequest, AskResponse, Candidate, Citation, DocumentInfo, HealthResponse,
                      SearchHit, SearchRequest, SearchResponse, UploadResponse, UploadResultItem)

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def _pages(metadata: dict) -> str:
    start, end = metadata["page_start"], metadata["page_end"]
    return str(start) if start == end else f"{start}-{end}"


def match_level(score: float) -> str:
    """Relevance in plain words for people, instead of a raw score."""
    if score >= 0.5:
        return "strong"
    return "partial" if score >= config.LOW_CONFIDENCE_SCORE else "weak"


def answer_response(answer: Answer) -> AskResponse:
    r = answer.retrieval
    candidates = [Candidate(source=c.metadata["source"], pages=_pages(c.metadata),
                            rerank=None if c.rerank_score is None else round(c.rerank_score, 4),
                            vector=round(c.dense_score, 4), used=c in r.chunks,
                            found_by=getattr(c, "found_by", "vector"))
                  for c in (r.chunks + r.rejected)[:10]]
    return AskResponse(
        question=answer.question, answer=answer.text, language=answer.language, refused=answer.refused,
        emergency=answer.emergency, safety_notice=answer.safety_notice,
        citations=[Citation(number=n, source=c.metadata["source"], title=c.metadata.get("title", ""),
                            pages=_pages(c.metadata), relevance=round(c.score, 4), match=match_level(c.score),
                            language=c.metadata.get("language", ""), excerpt=c.text,
                            private=c.metadata.get("owner") is not None, doc_id=c.metadata.get("doc_id", ""))
                   for n, c in answer.cited_sources],
        warnings=[w for w in answer.warnings if not (answer.refused and w.startswith("No passage"))],
        disclaimer=answer.disclaimer, seconds=round(answer.timings.get("total_s", 0.0), 2),
        details=AnswerDetails(seconds={k.removesuffix("_s"): round(v, 2) for k, v in answer.timings.items()},
                              reranked=r.reranked, cut_off=r.min_score, candidates=candidates))


def create_app(answerer: RAGAnswerer | None = None, api_key: str | None = None,
               processed_dir: Path = config.DATA_PROCESSED_DIR, logger: QueryLogger | None = None,
               raw_dir: Path = config.DATA_RAW_DIR, index_dir: Path = config.VECTORSTORE_DIR,
               web_dir: Path = config.WEB_DIR, accounts_db: Path | None = None,
               private_dir: Path = config.PRIVATE_DIR) -> FastAPI:
    """Build the app. Tests pass a ready answerer; normally the real models load at startup.

    With accounts_db set, people must sign in (staff accounts, see accounts.py); the API key, if
    one is set, still works for scripts. Without it the API behaves as before: open on localhost,
    or protected by the API key alone."""
    api_key = config.API_KEY if api_key is None else api_key
    logger = logger or QueryLogger()
    accounts = Accounts(accounts_db) if accounts_db else None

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
        version="0.2.0",
        description="Answers health questions in Arabic and English using only the indexed documents, "
                    "with citations. Not a substitute for professional medical advice.",
        lifespan=lifespan,
    )

    def _key_ok(x_api_key: str | None) -> bool:
        return bool(api_key and x_api_key and secrets.compare_digest(x_api_key, api_key))

    def require_key(request: Request,
                    x_api_key: str | None = Header(None, description="Required only if the server sets API_KEY")):
        """Signed-in person (when accounts are on) or the API key."""
        if accounts is not None:
            if accounts.user_for(request.cookies.get(COOKIE)) or _key_ok(x_api_key):
                return
            raise HTTPException(status_code=401, detail="Sign in first.")
        if api_key and not _key_ok(x_api_key):
            raise HTTPException(status_code=401, detail="Missing or wrong X-API-Key header.")

    def require_admin(request: Request, x_api_key: str | None = Header(None)):
        """Usage numbers and adding documents are for admins (or the API key)."""
        if accounts is not None and not _key_ok(x_api_key):
            user = accounts.user_for(request.cookies.get(COOKIE))
            if not user:
                raise HTTPException(status_code=401, detail="Sign in first.")
            if user["role"] != "admin":
                raise HTTPException(status_code=403, detail="Only admins can do this.")
        elif accounts is None:
            require_key(request, x_api_key)

    if accounts is not None:
        app.include_router(build_router(accounts)[0])

    def mine(request: Request) -> dict:
        """{'owner': user id} for a signed-in person, so their private files are searched too."""
        user = accounts.user_for(request.cookies.get(COOKIE)) if accounts is not None else None
        return {"owner": user["id"]} if user else {}

    def require_user(request: Request) -> dict:
        """Private files belong to an account, so they need a signed-in person (not the API key)."""
        user = accounts.user_for(request.cookies.get(COOKIE)) if accounts is not None else None
        if not user:
            raise HTTPException(status_code=401, detail="Sign in first.")
        return user
    app.state.accounts = accounts

    def get_answerer(request: Request) -> RAGAnswerer:
        return request.app.state.answerer

    # ---- web interface ---------------------------------------------------------------------
    if web_dir.is_dir():
        app.mount("/static", StaticFiles(directory=web_dir), name="static")

    @app.get("/config", include_in_schema=False)
    def web_config() -> dict:
        """What the web page needs to know before anyone signs in."""
        return {"accounts": accounts is not None, "needs_first_admin": bool(accounts and not accounts.count_users())}

    @app.get("/", include_in_schema=False)
    def index():
        page = web_dir / "index.html"
        if page.exists():
            return FileResponse(page, headers={"Cache-Control": "no-cache"})
        return HTMLResponse(
            "<body style='font-family:system-ui;max-width:34rem;margin:15vh auto;padding:0 1.5rem;line-height:1.6'>"
            "<h1>The website is not built yet</h1>"
            "<p>Install <a href='https://nodejs.org'>Node.js</a>, then run these in the <code>frontend</code> folder "
            "and restart the server:</p><pre>npm ci<br>npm run build</pre>"
            "<p>The API still works: <a href='/docs'>/docs</a></p></body>")

    # ---- status ----------------------------------------------------------------------------
    @app.get("/health", response_model=HealthResponse, tags=["status"])
    def health(request: Request) -> HealthResponse:
        a = get_answerer(request)
        problems = []
        store = getattr(a.retriever, "store", None)
        passages = store.count() if store is not None else 0
        documents = len(list_documents(processed_dir))
        if passages == 0:
            problems.append("The knowledge base is empty: add documents first.")
        reranker = getattr(a.retriever, "reranker", None)
        return HealthResponse(
            status="ok" if not problems else "degraded", documents=documents, passages=passages,
            llm=getattr(a.llm, "model_name", "unknown"), embedding_model=config.EMBEDDING_MODEL,
            reranker=getattr(reranker, "model_name", None), problems=problems)

    @app.get("/stats", tags=["status"], dependencies=[Depends(require_admin)])
    def stats(days: int | None = None) -> dict:
        """Usage summary from the privacy-safe logs (no question text unless LOG_QUESTIONS=true)."""
        return summarize(read_records(logger.log_dir, days))

    # ---- questions ---------------------------------------------------------------------------
    @app.post("/ask", response_model=AskResponse, tags=["questions"], dependencies=[Depends(require_key)])
    def ask(body: AskRequest, request: Request) -> AskResponse:
        """Answer a question from the documents, with numbered citations."""
        a = get_answerer(request)
        with request.app.state.lock:
            try:
                answer = a.answer(body.question, language_filter=body.source_language, **mine(request))
            except Exception as exc:   # most often: Ollama is not running
                raise HTTPException(status_code=503, detail=f"The answer could not be generated: {exc}") from exc
        logger.log(answer, channel="api")
        return answer_response(answer)

    @app.post("/ask/stream", tags=["questions"], dependencies=[Depends(require_key)])
    def ask_stream(body: AskRequest, request: Request) -> StreamingResponse:
        """Answer as a stream of JSON lines (application/x-ndjson), in this order:
        {"type": "notice", "text"} only for possible emergencies, then {"type": "token", "text"}
        pieces of the answer, then {"type": "done", "answer": AskResponse} with the checked final
        answer, or {"type": "error", "detail"}."""
        a = get_answerer(request)
        lock = request.app.state.lock
        events: queue.Queue = queue.Queue()
        own = mine(request)

        def work() -> None:
            try:
                with lock:
                    answer = a.answer(body.question, language_filter=body.source_language,
                                      on_token=lambda t: events.put({"type": "token", "text": t}),
                                      on_notice=lambda t: events.put({"type": "notice", "text": t}), **own)
                logger.log(answer, channel="web")
                events.put({"type": "done", "answer": answer_response(answer).model_dump()})
            except Exception as exc:   # most often: Ollama is not running
                events.put({"type": "error", "detail": f"The answer could not be generated: {exc}"})
            finally:
                events.put(None)

        threading.Thread(target=work, daemon=True).start()

        def lines():
            while (event := events.get()) is not None:
                yield json.dumps(event, ensure_ascii=False) + "\n"

        return StreamingResponse(lines(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/search", response_model=SearchResponse, tags=["questions"], dependencies=[Depends(require_key)])
    def search(body: SearchRequest, request: Request) -> SearchResponse:
        """Find the most relevant passages without generating an answer."""
        a = get_answerer(request)
        with request.app.state.lock:
            result = a.retriever.retrieve(body.query, top_k=body.k, language=body.source_language, **mine(request))
        return SearchResponse(query=result.query, hits=[
            SearchHit(source=c.metadata["source"], pages=_pages(c.metadata), language=c.metadata.get("language", ""),
                      relevance=round(c.score, 4), vector_similarity=round(c.dense_score, 4), text=c.text)
            for c in result.chunks])

    # ---- documents ---------------------------------------------------------------------------
    @app.get("/documents", response_model=list[DocumentInfo], tags=["documents"],
             dependencies=[Depends(require_key)])
    def documents() -> list[DocumentInfo]:
        """The documents the assistant answers from."""
        return [DocumentInfo(source=d["source"], title=d["title"], language=d["language"], pages=d["pages"],
                             warnings=d.get("warnings", [])) for d in list_documents(processed_dir)]

    @app.get("/documents/file/{name}", tags=["documents"], dependencies=[Depends(require_key)])
    def document_file(name: str) -> FileResponse:
        """The original file of one document, to read in the browser."""
        known = {d["source"] for d in list_documents(processed_dir)}   # only listed documents: no path tricks
        path = raw_dir / name
        if name not in known or not path.is_file():
            raise HTTPException(status_code=404, detail="This document's file was not found.")
        return FileResponse(path, filename=name, content_disposition_type="inline")

    @app.post("/documents", response_model=UploadResponse, tags=["documents"],
              dependencies=[Depends(require_admin)])   # the library is shared, so only admins add to it
    def upload(request: Request, files: list[UploadFile] = File(...)) -> UploadResponse:
        """Add PDF, DOCX, TXT or MD files (Arabic or English, up to 50 MB each). Each file is checked:
        unsupported or text-less files are refused, duplicates skipped. The knowledge base is then
        rebuilt so the new documents can be cited straight away."""
        a = get_answerer(request)
        results = []
        for f in files:
            data = f.file.read(MAX_UPLOAD_BYTES + 1)
            if len(data) > MAX_UPLOAD_BYTES:
                results.append(UploadResultItem(filename=f.filename or "file", status="rejected",
                                                message="Larger than 50 MB."))
                continue
            r = save_upload(f.filename or "document", data, raw_dir=raw_dir)
            results.append(UploadResultItem(filename=r.filename, status=r.status, message=r.message,
                                            warnings=r.warnings))
        store = getattr(a.retriever, "store", None)
        if any(r.status == "added" for r in results):
            with request.app.state.lock:
                rebuild_knowledge_base(a.retriever.embedder, store, raw_dir=raw_dir,
                                       processed_dir=processed_dir, index_dir=index_dir)
        return UploadResponse(results=results, documents=len(list_documents(processed_dir)),
                              passages=store.count() if store is not None else 0)

    # ---- private files: one person's own documents, searched only for their questions ----------
    def _models(request: Request):
        retriever = get_answerer(request).retriever
        store, embedder = getattr(retriever, "store", None), getattr(retriever, "embedder", None)
        if store is None or embedder is None or not hasattr(store, "add_private"):
            raise HTTPException(status_code=503, detail="Private files are not available on this server.")
        return store, embedder

    @app.get("/documents/mine", response_model=list[MyDocument], tags=["documents"])
    def my_documents(user: dict = Depends(require_user)) -> list[MyDocument]:
        """The signed-in person's own private files."""
        return [MyDocument(doc_id=d["doc_id"], source=d["source"], title=d["title"], language=d["language"],
                           pages=d["pages"], warnings=d.get("warnings", [])) for d in list_private(private_dir, user["id"])]

    @app.post("/documents/mine", response_model=UploadResponse, tags=["documents"])
    def upload_mine(request: Request, files: list[UploadFile] = File(...),
                    user: dict = Depends(require_user)) -> UploadResponse:
        """Add files only the signed-in person can ask about and open. The shared library is not changed."""
        store, embedder = _models(request)
        results = []
        for f in files:
            data = f.file.read(MAX_UPLOAD_BYTES + 1)
            if len(data) > MAX_UPLOAD_BYTES:
                results.append(UploadResultItem(filename=f.filename or "file", status="rejected",
                                                message="Larger than 50 MB."))
                continue
            with request.app.state.lock:       # embedding uses the GPU
                r = add_private(private_dir, user["id"], f.filename or "document", data, store, embedder,
                                shared_raw=raw_dir)
            results.append(UploadResultItem(filename=r.filename, status=r.status, message=r.message,
                                            warnings=r.warnings))
        return UploadResponse(results=results, documents=len(list_private(private_dir, user["id"])),
                              passages=store.count_private(user["id"]))

    @app.get("/documents/mine/{doc_id}/file", tags=["documents"])
    def my_document_file(doc_id: str, user: dict = Depends(require_user)) -> FileResponse:
        path = private_file(private_dir, user["id"], doc_id)
        if path is None:      # also the answer for someone else's file: it does not exist for you
            raise HTTPException(status_code=404, detail="This file was not found.")
        return FileResponse(path, filename=path.name, content_disposition_type="inline")

    @app.delete("/documents/mine/{doc_id}", tags=["documents"])
    def remove_mine(doc_id: str, request: Request, user: dict = Depends(require_user)) -> dict:
        store, _ = _models(request)
        if not remove_private(private_dir, user["id"], doc_id, store):
            raise HTTPException(status_code=404, detail="This file was not found.")
        return {"removed": doc_id}

    return app
