"""Private files: one person's documents are searched and opened only by that person.

Uses the real vector store (in a temp folder) with a tiny fake embedding model, so the owner
filter is really exercised. No GPU, no Ollama.
"""
import hashlib
import json
import math

from fastapi.testclient import TestClient

from healthcare_rag.api import create_app
from healthcare_rag.chunking.chunker import Chunk, Chunker
from healthcare_rag.generation import RAGAnswerer
from healthcare_rag.indexing import VectorStore
from healthcare_rag.monitoring import QueryLogger
from healthcare_rag.retrieval import Retriever

from test_generation import FakeLLM

PW = "correct-horse-42"
SECRET = ("Night shift handover notes for ward seven. The spare oxygen cylinder key is kept in the "
          "blue cabinet behind the reception desk. Check the cylinder gauge at the start of every shift. ") * 3


class WordEmbedder:
    """Deterministic bag-of-words vectors: texts that share words are close."""
    model_name = "fake-words"
    dimension = 64

    def _vector(self, text):
        v = [0.0] * self.dimension
        for word in text.lower().split():
            v[int(hashlib.md5(word.strip(".,?!:").encode()).hexdigest(), 16) % self.dimension] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    def embed_documents(self, texts):
        return [self._vector(t) for t in texts]

    def embed_query(self, text):
        return self._vector(text)


def make_app(tmp_path, monkeypatch):
    monkeypatch.setattr("healthcare_rag.private_docs.default_chunker",
                        lambda: Chunker(count_tokens=lambda t: len(t.split()), max_tokens=80, overlap_tokens=10, min_tokens=5))
    store, embedder = VectorStore(path=tmp_path / "index", collection="test"), WordEmbedder()
    shared = Chunk(chunk_id="d1-0", doc_id="d1", source="dash.pdf", title="DASH", language="en", page_start=1,
                   page_end=1, chunk_index=0, text="The DASH eating plan limits sodium to 2,300 mg a day.", token_count=11)
    store.rebuild([shared], embedder)
    for folder in ("processed", "raw"):
        (tmp_path / folder).mkdir()
    (tmp_path / "processed" / "manifest.json").write_text(json.dumps([
        {"doc_id": "d1", "source": "dash.pdf", "title": "DASH", "language": "en", "pages": 1, "chars": 10, "warnings": []}]),
        encoding="utf-8")
    retriever = Retriever(store, embedder, reranker=None, top_k=3, candidate_k=3, min_score=0.2)
    app = create_app(answerer=RAGAnswerer(retriever, FakeLLM("See the source [1].")), api_key="k",
                     processed_dir=tmp_path / "processed", raw_dir=tmp_path / "raw", index_dir=tmp_path / "index",
                     accounts_db=tmp_path / "accounts.db", private_dir=tmp_path / "private",
                     logger=QueryLogger(log_dir=tmp_path / "logs", enabled=True))
    return app, store, embedder, shared


def join(client, code, email):
    return client.post("/auth/join", json={"code": code, "email": email, "name": "N", "password": PW})


def sources(client, **kwargs):
    return [h["source"] for h in client.post("/search", json={"query": "where is the oxygen cylinder key", "k": 3},
                                             **kwargs).json()["hits"]]


def test_private_file_is_only_for_its_owner(tmp_path, monkeypatch):
    app, store, embedder, shared = make_app(tmp_path, monkeypatch)
    with TestClient(app) as admin, TestClient(app) as sara, TestClient(app) as omar, TestClient(app) as script:
        join(admin, app.state.accounts.first_admin_invite(), "admin@clinic.test")
        for client, email in ((sara, "sara@clinic.test"), (omar, "omar@clinic.test")):
            join(client, admin.post("/admin/invites", json={"role": "staff"}).json()["code"], email)

        up = sara.post("/documents/mine", files={"files": ("handover.txt", SECRET.encode(), "text/plain")}).json()
        assert up["results"][0]["status"] == "added" and up["documents"] == 1 and up["passages"] >= 1
        mine = sara.get("/documents/mine").json()
        assert [d["source"] for d in mine] == ["handover.txt"]

        # Sara's own questions find it, and the citation is marked private
        assert "handover.txt" in sources(sara)
        cited = sara.post("/ask", json={"question": "where is the oxygen cylinder key"}).json()["citations"]
        assert cited[0]["source"] == "handover.txt" and cited[0]["private"] is True
        assert sara.get(f"/documents/mine/{mine[0]['doc_id']}/file").status_code == 200

        # nobody else does: another staff member, the admin, or a script with the API key
        for other in (omar, admin):
            assert "handover.txt" not in sources(other)
            assert other.get("/documents/mine").json() == []
            assert other.get(f"/documents/mine/{mine[0]['doc_id']}/file").status_code == 404
            assert other.delete(f"/documents/mine/{mine[0]['doc_id']}").status_code == 404
            assert "handover.txt" not in [d["source"] for d in other.get("/documents").json()]
        assert "handover.txt" not in sources(script, headers={"X-API-Key": "k"})
        assert script.get("/documents/mine", headers={"X-API-Key": "k"}).status_code == 401
        assert admin.get("/documents/file/handover.txt").status_code == 404        # not in the shared library
        assert not list((tmp_path / "raw").rglob("*"))                             # and not in the shared folder

        # a rebuild of the shared index (what an admin upload does) leaves private passages alone
        store.rebuild([shared], embedder)
        assert "handover.txt" in sources(sara) and store.count_private(sara.get("/auth/me").json()["id"]) >= 1

        # the owner can remove it, and then it is gone from their answers too
        assert sara.delete(f"/documents/mine/{mine[0]['doc_id']}").status_code == 200
        assert sara.get("/documents/mine").json() == [] and "handover.txt" not in sources(sara)
        assert not list((tmp_path / "private").rglob("handover.txt"))


def test_private_upload_rejects_what_is_already_shared(tmp_path, monkeypatch):
    app, *_ = make_app(tmp_path, monkeypatch)
    (tmp_path / "raw" / "leaflet.txt").write_bytes(SECRET.encode())
    with TestClient(app) as admin:
        join(admin, app.state.accounts.first_admin_invite(), "admin@clinic.test")
        result = admin.post("/documents/mine", files={"files": ("copy.txt", SECRET.encode(), "text/plain")}).json()
    assert result["results"][0]["status"] == "duplicate" and result["documents"] == 0


def test_admin_private_file_never_reaches_the_clinic_documents(tmp_path, monkeypatch):
    app, store, *_ = make_app(tmp_path, monkeypatch)
    manifest = (tmp_path / "processed" / "manifest.json")
    before, shared_passages = manifest.read_text(encoding="utf-8"), store.count()
    with TestClient(app) as admin, TestClient(app) as staff:
        join(admin, app.state.accounts.first_admin_invite(), "admin@clinic.test")
        join(staff, admin.post("/admin/invites", json={"role": "staff"}).json()["code"], "s@clinic.test")
        up = admin.post("/documents/mine", files={"files": ("handover.txt", SECRET.encode(), "text/plain")}).json()
        assert up["results"][0]["status"] == "added"
        assert "handover.txt" in sources(admin)                                   # the admin can use it
        assert [d["source"] for d in admin.get("/documents").json()] == ["dash.pdf"]   # the clinic list is unchanged
        assert "handover.txt" not in sources(staff)                               # and staff answers never see it
    assert manifest.read_text(encoding="utf-8") == before and store.count() == shared_passages
    assert not list((tmp_path / "raw").rglob("*"))
