"""Vector store behaviour with a tiny offline bag-of-words embedder (no model download needed)."""
import hashlib
import math

import pytest

from healthcare_rag.chunking import Chunk
from healthcare_rag.indexing import EmbeddingModelMismatch, VectorStore, embedding_text


class BagOfWordsEmbedder:
    def __init__(self, model_name: str = "test-bow", dimension: int = 64):
        self.model_name = model_name
        self.dimension = dimension

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        for word in text.lower().replace("?", " ").replace(".", " ").split():
            vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dimension] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts):
        return [self._vector(t) for t in texts]

    def embed_query(self, text):
        return self._vector(text)


def make_chunk(i: int, text: str, language: str = "en", pages=(1, 1)) -> Chunk:
    return Chunk(chunk_id=f"doc::c{i:04d}", doc_id="doc", source="leaflet.pdf", title="Health-leaflet",
                 language=language, page_start=pages[0], page_end=pages[1], chunk_index=i,
                 text=text, token_count=len(text.split()))


CHUNKS = [
    make_chunk(0, "insulin helps sugar enter cells diabetes"),
    make_chunk(1, "salt sodium raises blood pressure", pages=(2, 3)),
    make_chunk(2, "ضغط الدم المرتفع والملح", language="ar"),
]


@pytest.fixture
def store(tmp_path):
    return VectorStore(path=tmp_path / "index", collection="test")


def test_rebuild_and_search_ranks_best_match_first(store):
    embedder = BagOfWordsEmbedder()
    assert store.rebuild(CHUNKS, embedder) == 3
    assert store.count() == 3

    hits = store.search("does salt raise blood pressure", embedder, k=2)
    assert hits[0].chunk_id == "doc::c0001"
    assert hits[0].score >= hits[1].score
    assert hits[0].citation == "leaflet.pdf, p. 2-3"
    assert hits[0].metadata["language"] == "en"


def test_language_filter(store):
    embedder = BagOfWordsEmbedder()
    store.rebuild(CHUNKS, embedder)
    hits = store.search("blood pressure", embedder, k=5, where={"language": "ar"})
    assert [h.chunk_id for h in hits] == ["doc::c0002"]


def test_rebuild_replaces_instead_of_appending(store):
    embedder = BagOfWordsEmbedder()
    store.rebuild(CHUNKS, embedder)
    store.rebuild(CHUNKS[:1], embedder)
    assert store.count() == 1


def test_model_mismatch_is_detected(store):
    store.rebuild(CHUNKS, BagOfWordsEmbedder(model_name="model-a"))
    with pytest.raises(EmbeddingModelMismatch):
        store.search("insulin", BagOfWordsEmbedder(model_name="model-b"))


def test_missing_index_gives_helpful_error(store):
    with pytest.raises(RuntimeError, match="build_index"):
        store.search("insulin", BagOfWordsEmbedder())
    assert store.count() == 0


def test_embedding_text_includes_clean_title():
    assert embedding_text("nyc-blood_pressure", "text") == "nyc blood pressure\n\ntext"
