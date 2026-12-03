"""Chunking rules, tested with a whitespace token counter (1 word = 1 token) so tests run offline."""
import pytest

from healthcare_rag.chunking import Chunker, load_chunks, save_chunks
from healthcare_rag.chunking.tokenizer import whitespace_counter
from healthcare_rag.chunking.units import split_units
from healthcare_rag.ingestion import Document, Page


def sentence(n_words: int, tag: str) -> str:
    """A sentence of exactly n_words words ending with a unique tag."""
    return " ".join(["w"] * (n_words - 1) + [f"{tag}."])


def make_doc(*pages: str) -> Document:
    return Document(
        doc_id="doc-1234abcd", source="doc.pdf", file_type="pdf", title="Doc", language="en",
        sha256="0" * 64, pages=[Page(page_number=i, text=t, language="en") for i, t in enumerate(pages, start=1)],
    )


def chunker(**kwargs) -> Chunker:
    return Chunker(count_tokens=whitespace_counter, **kwargs)


def test_split_units_sentences_bullets_headings_arabic():
    text = ("This is line one\ncontinued here. Second sentence e.g. with abbreviation.\n"
            "- bullet one\ncontinues\n## Title\nما هو السكري؟ هو مرض مزمن.")
    assert split_units(text) == [
        "This is line one continued here.",
        "Second sentence e.g. with abbreviation.",
        "- bullet one continues",
        "## Title",
        "ما هو السكري؟",
        "هو مرض مزمن.",
    ]


def test_chunks_never_exceed_max_and_overlap_whole_sentences():
    doc = make_doc(" ".join(sentence(5, f"s{i}") for i in range(10)))
    chunks = chunker(max_tokens=20, overlap_tokens=6, min_tokens=5).chunk(doc)

    assert len(chunks) > 1
    assert all(c.token_count <= 20 for c in chunks)
    for prev, nxt in zip(chunks, chunks[1:]):
        last_sentence = prev.text.split("\n")[-1]
        assert nxt.text.split("\n")[0] == last_sentence      # overlap = last whole sentence


def test_page_boundary_starts_new_chunk_with_correct_pages():
    doc = make_doc(f"{sentence(6, 'a')} {sentence(6, 'b')}", f"{sentence(6, 'c')} {sentence(6, 'd')}")
    chunks = chunker(max_tokens=20, overlap_tokens=0, min_tokens=5).chunk(doc)

    assert [(c.page_start, c.page_end) for c in chunks] == [(1, 1), (2, 2)]
    assert chunks[1].page_label == "2"


def test_tiny_last_chunk_is_merged():
    doc = make_doc(" ".join([sentence(6, "a"), sentence(6, "b"), sentence(6, "c"), sentence(3, "d")]))
    chunks = chunker(max_tokens=20, overlap_tokens=0, min_tokens=8).chunk(doc)

    assert len(chunks) == 1
    assert chunks[0].text.endswith("d.")


def test_over_long_sentence_is_cut_into_windows():
    doc = make_doc(sentence(25, "long"))
    chunks = chunker(max_tokens=10, overlap_tokens=0, min_tokens=3).chunk(doc)

    assert [c.token_count for c in chunks] == [10, 10, 5]


def test_heading_starts_new_chunk_without_overlap():
    doc = make_doc(f"{sentence(6, 'intro')}\n## Treatment\n{sentence(6, 'body')}")
    chunks = chunker(max_tokens=50, overlap_tokens=10, min_tokens=5).chunk(doc)

    assert len(chunks) == 2
    assert chunks[1].text.startswith("## Treatment")


def test_metadata_and_jsonl_roundtrip(tmp_path):
    chunks = chunker(max_tokens=20, overlap_tokens=0, min_tokens=5).chunk(
        make_doc(sentence(12, "a"), sentence(12, "b")))
    assert [c.chunk_id for c in chunks] == ["doc-1234abcd::c0000", "doc-1234abcd::c0001"]
    assert all(c.source == "doc.pdf" and c.language == "en" for c in chunks)

    path = tmp_path / "chunks.jsonl"
    save_chunks(chunks, path)
    assert load_chunks(path) == chunks


@pytest.mark.parametrize("kwargs", [
    {"max_tokens": 10, "overlap_tokens": 10, "min_tokens": 5},
    {"max_tokens": 10, "overlap_tokens": 2, "min_tokens": 0},
    {"max_tokens": 10, "overlap_tokens": 2, "min_tokens": 11},
])
def test_invalid_settings_rejected(kwargs):
    with pytest.raises(ValueError):
        chunker(**kwargs)
