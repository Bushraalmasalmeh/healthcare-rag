"""Retriever logic with offline fakes (no model downloads)."""
import pytest

from healthcare_rag.indexing import VectorStore
from healthcare_rag.retrieval import Retriever, build_where

from test_vector_store import BagOfWordsEmbedder, make_chunk


class KeywordReranker:
    """Scores 0.9 if the passage contains the keyword, else 0.01."""
    model_name = "keyword-reranker"

    def __init__(self, keyword: str):
        self.keyword = keyword
        self.calls = 0

    def score(self, query, passages):
        self.calls += 1
        return [0.9 if self.keyword in p else 0.01 for p in passages]


CHUNKS = [
    make_chunk(0, "blood pressure blood pressure blood pressure numbers"),
    make_chunk(1, "blood pressure and sodium limit 2300 mg per day"),
    make_chunk(2, "ضغط الدم والصوديوم 2300 مجم", language="ar"),
    make_chunk(3, "insulin and diabetes care"),
]


@pytest.fixture
def store(tmp_path):
    s = VectorStore(path=tmp_path / "index", collection="test")
    s.rebuild(CHUNKS, BagOfWordsEmbedder())
    return s


def test_reranker_reorders_and_cuts_off(store):
    retriever = Retriever(store, BagOfWordsEmbedder(), reranker=KeywordReranker("2300"),
                          top_k=3, candidate_k=4, min_score=0.5)
    result = retriever.retrieve("blood pressure")

    assert result.reranked
    assert {c.chunk_id for c in result.chunks} == {"doc::c0001", "doc::c0002"}   # only the "2300" passages
    assert all(c.rerank_score == 0.9 for c in result.chunks)
    assert len(result.rejected) == 2                                           # below the cut-off
    assert result.found and result.best_score == 0.9


def test_nothing_relevant_means_not_found(store):
    retriever = Retriever(store, BagOfWordsEmbedder(), reranker=KeywordReranker("no-such-word"),
                          top_k=3, candidate_k=4, min_score=0.5)
    result = retriever.retrieve("broken arm treatment")
    assert not result.found
    assert result.chunks == []
    assert result.best_score == 0.01


def test_dense_only_uses_cosine_cut_off(store):
    retriever = Retriever(store, BagOfWordsEmbedder(), reranker=None, top_k=2, candidate_k=2, min_score=0.3)
    result = retriever.retrieve("insulin diabetes")
    assert not result.reranked
    assert result.chunks[0].chunk_id == "doc::c0003"
    assert result.chunks[0].rerank_score is None


def test_language_filter_applied(store):
    retriever = Retriever(store, BagOfWordsEmbedder(), reranker=KeywordReranker("2300"),
                          top_k=3, candidate_k=4, min_score=0.5)
    result = retriever.retrieve("blood pressure", language="ar")
    assert [c.chunk_id for c in result.chunks] == ["doc::c0002"]


def test_build_where():
    assert build_where() is None
    assert build_where(language="ar") == {"language": {"$in": ["ar", "mixed"]}}
    assert build_where(language="en", doc_ids=["a"]) == {
        "$and": [{"language": {"$in": ["en", "mixed"]}}, {"doc_id": {"$in": ["a"]}}]}


def test_invalid_input_rejected(store):
    with pytest.raises(ValueError):
        Retriever(store, BagOfWordsEmbedder(), top_k=5, candidate_k=2)
    with pytest.raises(ValueError):
        Retriever(store, BagOfWordsEmbedder()).retrieve("   ")


class ListReranker:
    """Gives the passages fixed scores, best first, whatever they say."""
    model_name = "list-reranker"

    def __init__(self, scores):
        self.scores = scores

    def score(self, query, passages):
        return self.scores[:len(passages)]


def test_weak_extra_passage_is_dropped_next_to_a_strong_one(store):
    # 0.13 clears the fixed cut-off (0.1) but is far below the best passage (0.71)
    retriever = Retriever(store, BagOfWordsEmbedder(), reranker=ListReranker([0.71, 0.47, 0.13, 0.02]),
                          top_k=4, candidate_k=4, min_score=0.1, relative_min=0.25)
    result = retriever.retrieve("blood pressure")
    assert [c.score for c in result.chunks] == [0.71, 0.47]
    assert [c.score for c in result.rejected] == [0.13, 0.02]
    assert result.min_score == 0.1          # the "I don't know" cut-off itself is unchanged


def test_relative_cut_off_can_be_turned_off_and_never_empties_the_result(store):
    scores = [0.71, 0.47, 0.13, 0.02]
    off = Retriever(store, BagOfWordsEmbedder(), reranker=ListReranker(scores),
                    top_k=4, candidate_k=4, min_score=0.1, relative_min=0.0)
    assert [c.score for c in off.retrieve("blood pressure").chunks] == [0.71, 0.47, 0.13]

    strict = Retriever(store, BagOfWordsEmbedder(), reranker=ListReranker(scores),
                       top_k=4, candidate_k=4, min_score=0.1, relative_min=1.0)
    assert [c.score for c in strict.retrieve("blood pressure").chunks] == [0.71]   # the best one always stays

    with pytest.raises(ValueError):
        Retriever(store, BagOfWordsEmbedder(), relative_min=1.5)
