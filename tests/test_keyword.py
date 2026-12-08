"""Keyword (BM25) search and how the retriever mixes it with vector search. No models needed."""
from healthcare_rag.indexing import VectorStore
from healthcare_rag.indexing.keyword import KeywordIndex, matches, tokenize
from healthcare_rag.retrieval import Retriever, build_where

from test_vector_store import BagOfWordsEmbedder, make_chunk

CHUNKS = [
    make_chunk(0, "Keep blood pressure below 140/90 for most people with diabetes."),
    make_chunk(1, "The A1C test shows average blood sugar over three months."),
    make_chunk(2, "يتوقف بعض الأشخاص عن تناول الأدوية بسبب الآثار الجانبية", language="ar"),
    make_chunk(3, "Walk for thirty minutes on most days of the week."),
]


class SameVectorEmbedder(BagOfWordsEmbedder):
    """Every text gets the same vector, so vector search cannot tell passages apart."""

    def _vector(self, text):
        return [1.0] + [0.0] * (self.dimension - 1)


class EchoReranker:
    """Scores a passage by the share of query words it contains (stands in for the cross-encoder)."""
    model_name = "echo"

    def score(self, query, passages):
        words = set(tokenize(query))
        return [len(words & set(tokenize(p))) / (len(words) or 1) for p in passages]


def make_store(tmp_path, embedder=None):
    store = VectorStore(path=tmp_path / "index", collection="test")
    store.rebuild(CHUNKS, embedder or BagOfWordsEmbedder())
    return store


def test_tokenize_keeps_numbers_and_folds_arabic():
    assert tokenize("What is the A1C goal? Below 140/90, or 2,300 mg.") == ["a1c", "goal", "below", "140/90", "2,300", "mg"]
    # article, attached preposition and letter variants do not stop a match
    assert tokenize("الأدوية") == tokenize("أدوية") == tokenize("للأدوية")
    assert tokenize("السُّكَّري") == tokenize("سكري")          # diacritics removed
    assert tokenize("في من على") == []                          # stop words only


def test_bm25_ranks_exact_terms_and_returns_nothing_without_a_shared_word():
    index = KeywordIndex([c.chunk_id for c in CHUNKS], [c.text for c in CHUNKS],
                         [{"title": c.title, "language": c.language} for c in CHUNKS])
    assert index.search("A1C", k=3)[0][0] == 1
    assert index.search("140/90", k=3)[0][0] == 0
    assert index.search("لماذا يتوقف الأشخاص عن الأدوية؟", k=3)[0][0] == 2
    assert index.search("broken arm treatment", k=3) == []
    assert index.search("what is the", k=3) == []               # stop words only


def test_where_filter_matches_like_chroma():
    meta = {"language": "mixed", "doc_id": "d1"}
    assert matches(meta, None)
    assert matches(meta, build_where("ar"))                     # "ar" also accepts mixed passages
    assert not matches(meta, build_where("ar", ["other"]))
    assert not matches({"language": "en"}, build_where("ar"))


def test_store_keyword_search_filters_and_follows_a_rebuild(tmp_path):
    store = make_store(tmp_path)
    assert [h.chunk_id for h in store.keyword_search("A1C test")][0] == "doc::c0001"
    assert store.keyword_search("blood pressure", where=build_where("ar")) == []
    assert store.keyword_search("الأدوية", where=build_where("ar"))[0].metadata["language"] == "ar"

    store.rebuild([make_chunk(0, "Vaccines are stored between 2 and 8 degrees.")], BagOfWordsEmbedder())
    assert store.keyword_search("A1C test") == []               # the old passages are gone
    assert store.keyword_search("vaccines")[0].chunk_id == "doc::c0000"


def test_private_keyword_search_is_only_for_the_owner(tmp_path):
    store, embedder = make_store(tmp_path), BagOfWordsEmbedder()
    store.add_private([make_chunk(10, "The oxygen cylinder key is in the blue cabinet.")], embedder, owner=1)
    store.add_private([make_chunk(11, "The oxygen mask sizes are listed on the trolley.")], embedder, owner=2)

    assert [h.text for h in store.keyword_search_private("oxygen", owner=1)] == [
        "The oxygen cylinder key is in the blue cabinet."]
    assert [h.text for h in store.keyword_search_private("oxygen", owner=2)] == [
        "The oxygen mask sizes are listed on the trolley."]
    assert store.keyword_search_private("oxygen", owner=3) == []
    assert store.keyword_search("oxygen") == []                  # never in the shared search

    store.delete_private(1, "doc")
    assert store.keyword_search_private("oxygen", owner=1) == []
    assert len(store.keyword_search_private("oxygen", owner=2)) == 1


def test_hybrid_finds_an_exact_term_that_vector_search_misses(tmp_path):
    embedder = SameVectorEmbedder()
    store = make_store(tmp_path, embedder)
    args = dict(reranker=EchoReranker(), top_k=2, candidate_k=2, min_score=0.3, relative_min=0.0)

    vector_only = Retriever(store, embedder, hybrid=False, **args).retrieve("A1C test")
    hybrid = Retriever(store, embedder, hybrid=True, keyword_k=1, **args).retrieve("A1C test")

    assert hybrid.chunks[0].chunk_id == "doc::c0001"
    assert hybrid.chunks[0].found_by in ("keyword", "both")
    assert len(hybrid.chunks) + len(hybrid.rejected) <= 2        # still at most candidate_k to re-rank
    assert all(c.found_by == "vector" for c in vector_only.chunks + vector_only.rejected)


def test_hybrid_is_off_without_a_reranker_and_keeps_private_files_apart(tmp_path):
    embedder = BagOfWordsEmbedder()
    store = make_store(tmp_path)
    assert not Retriever(store, embedder, reranker=None, hybrid=True, min_score=0.0).hybrid

    store.add_private([make_chunk(10, "The oxygen cylinder key is in the blue cabinet.")], embedder, owner=1)
    retriever = Retriever(store, embedder, reranker=EchoReranker(), top_k=3, candidate_k=3, min_score=0.3,
                          hybrid=True, keyword_k=2)
    mine = retriever.retrieve("oxygen cylinder key", owner=1)
    assert mine.chunks[0].text.startswith("The oxygen cylinder key")
    for other in (retriever.retrieve("oxygen cylinder key", owner=2), retriever.retrieve("oxygen cylinder key")):
        assert all("oxygen" not in c.text for c in other.chunks + other.rejected)
