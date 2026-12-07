"""HTTP API with fake models (no GPU, no Ollama)."""
import json

import pytest
from fastapi.testclient import TestClient

from healthcare_rag.api import create_app
from healthcare_rag.generation import I_DONT_KNOW, RAGAnswerer
from healthcare_rag.monitoring import QueryLogger

from test_generation import SOURCES, FakeLLM, FakeRetriever


class FakeStore:
    def __init__(self, n):
        self.n = n

    def count(self):
        return self.n


def make_client(reply="DASH limits sodium to 2,300 mg per day [1].", sources=SOURCES, api_key="", tmp_path=None,
                passages=2):
    retriever = FakeRetriever(sources)
    retriever.store = FakeStore(passages)
    processed = tmp_path / "processed"
    processed.mkdir(exist_ok=True)
    (processed / "manifest.json").write_text(json.dumps([
        {"doc_id": "d1", "source": "doc1.pdf", "title": "DASH", "language": "en", "pages": 2, "chars": 10,
         "warnings": []}]), encoding="utf-8")
    raw = tmp_path / "raw"
    raw.mkdir(exist_ok=True)
    app = create_app(answerer=RAGAnswerer(retriever, FakeLLM(reply)), api_key=api_key, processed_dir=processed, raw_dir=raw,
                     logger=QueryLogger(log_dir=tmp_path / "logs", enabled=True))
    return TestClient(app)


def test_ask_returns_answer_with_citations(tmp_path):
    with make_client(tmp_path=tmp_path) as client:
        r = client.post("/ask", json={"question": "How much sodium does DASH allow?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "DASH limits sodium to 2,300 mg per day [1]."
    assert body["refused"] is False and body["emergency"] is False and body["language"] == "en"
    assert body["citations"] == [{"number": 1, "source": "doc1.pdf", "title": "T", "pages": "1", "relevance": 0.9,
                                  "match": "strong", "language": "en",
                                  "excerpt": SOURCES[0].text, "private": False, "doc_id": ""}]
    assert body["disclaimer"]


def test_ask_refuses_without_sources_and_flags_emergency(tmp_path):
    with make_client(sources=[], tmp_path=tmp_path) as client:
        body = client.post("/ask", json={"question": "عندي ألم في الصدر"}).json()
    assert body["refused"] is True and body["answer"] == I_DONT_KNOW["ar"]
    assert body["emergency"] is True and body["safety_notice"]
    assert body["citations"] == [] and body["warnings"] == []


def test_search_documents_and_health(tmp_path):
    with make_client(tmp_path=tmp_path) as client:
        hits = client.post("/search", json={"query": "sodium", "k": 2}).json()["hits"]
        docs = client.get("/documents").json()
        health = client.get("/health").json()
    assert [h["source"] for h in hits] == ["doc1.pdf", "doc2.pdf"]
    assert docs[0]["title"] == "DASH"
    assert health["status"] == "ok" and health["documents"] == 1 and health["passages"] == 2


def test_stats_counts_logged_questions_without_text(tmp_path):
    with make_client(tmp_path=tmp_path) as client:
        client.post("/ask", json={"question": "How much sodium does DASH allow?"})
        stats = client.get("/stats").json()
    assert stats["questions"] == 1 and stats["by_channel"] == {"api": 1}
    raw = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "logs").glob("queries-*.jsonl"))
    assert "sodium" not in raw


def test_health_degraded_when_index_empty(tmp_path):
    with make_client(tmp_path=tmp_path, passages=0) as client:
        health = client.get("/health").json()
    assert health["status"] == "degraded" and health["problems"]


@pytest.mark.parametrize("payload", [{"question": ""}, {"question": "x" * 2001}, {"question": "q", "source_language": "fr"}])
def test_invalid_requests_rejected(tmp_path, payload):
    with make_client(tmp_path=tmp_path) as client:
        assert client.post("/ask", json=payload).status_code == 422


def test_api_key_required_when_configured(tmp_path):
    with make_client(tmp_path=tmp_path, api_key="s3cret") as client:
        assert client.post("/ask", json={"question": "q"}).status_code == 401
        assert client.post("/ask", json={"question": "q"}, headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.post("/ask", json={"question": "q"}, headers={"X-API-Key": "s3cret"}).status_code == 200
        assert client.get("/health").status_code == 200          # health stays open for monitoring


def test_llm_failure_returns_503(tmp_path):
    class BrokenLLM(FakeLLM):
        def stream(self, messages):
            raise ConnectionError("Ollama not reachable")
            yield  # pragma: no cover

    retriever = FakeRetriever(SOURCES)
    retriever.store = FakeStore(2)
    app = create_app(answerer=RAGAnswerer(retriever, BrokenLLM("")), api_key="", processed_dir=tmp_path,
                     logger=QueryLogger(log_dir=tmp_path / "logs", enabled=False))
    with TestClient(app) as client:
        r = client.post("/ask", json={"question": "q"})
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]


def test_document_file_serves_only_listed_documents(tmp_path):
    with make_client(tmp_path=tmp_path) as client:
        (tmp_path / "raw" / "doc1.pdf").write_bytes(b"%PDF-1.4 test")
        (tmp_path / "raw" / "secret.txt").write_text("not a listed document", encoding="utf-8")
        listed = client.get("/documents/file/doc1.pdf")
        unlisted = client.get("/documents/file/secret.txt")
        outside = client.get("/documents/file/..%2Fprocessed%2Fmanifest.json")
    assert listed.status_code == 200 and listed.content == b"%PDF-1.4 test"
    assert listed.headers["content-disposition"].startswith("inline")
    assert unlisted.status_code == 404 and outside.status_code == 404
