"""Uploading documents and rebuilding the knowledge base (offline fakes, temporary folders)."""
import pytest

from healthcare_rag.chunking import Chunker
from healthcare_rag.chunking.tokenizer import whitespace_counter
from healthcare_rag.indexing import VectorStore
from healthcare_rag.knowledge_base import (index_is_current, list_documents, rebuild_knowledge_base, safe_filename,
                                           save_upload)

from test_vector_store import BagOfWordsEmbedder

TEXT_EN = b"High blood pressure often has no symptoms. Check your blood pressure regularly at home."
TEXT_AR = "داء السكري حالة يكون فيها مستوى سكر الدم مرتفعا جدا ويحتاج إلى متابعة منتظمة.".encode("utf-8")


@pytest.fixture
def dirs(tmp_path):
    return {"raw": tmp_path / "raw", "processed": tmp_path / "processed", "index": tmp_path / "index"}


def rebuild(dirs):
    return rebuild_knowledge_base(
        BagOfWordsEmbedder(), store=VectorStore(path=dirs["index"], collection="test"),
        chunker=Chunker(whitespace_counter, max_tokens=50, overlap_tokens=5, min_tokens=5),
        raw_dir=dirs["raw"], processed_dir=dirs["processed"], index_dir=dirs["index"])


def test_upload_checks(dirs):
    added = save_upload("bp.txt", TEXT_EN, raw_dir=dirs["raw"])
    assert added.status == "added" and (dirs["raw"] / "bp.txt").exists()

    assert save_upload("copy.txt", TEXT_EN, raw_dir=dirs["raw"]).status == "duplicate"
    assert save_upload("notes.xlsx", b"data", raw_dir=dirs["raw"]).status == "rejected"
    assert save_upload("empty.txt", b"   \n  ", raw_dir=dirs["raw"]).status == "rejected"   # no text

    renamed = save_upload("bp.txt", TEXT_AR, raw_dir=dirs["raw"])      # same name, new content
    assert renamed.status == "added" and renamed.filename == "bp (2).txt"
    assert "language: ar" in renamed.message


def test_rebuild_lists_documents_and_tracks_changes(dirs):
    save_upload("bp.txt", TEXT_EN, raw_dir=dirs["raw"])
    assert not index_is_current(dirs["raw"], dirs["index"])

    summary = rebuild(dirs)
    assert summary.documents == 1 and summary.chunks >= 1
    assert index_is_current(dirs["raw"], dirs["index"])
    assert [d["source"] for d in list_documents(dirs["processed"])] == ["bp.txt"]

    save_upload("diabetes_ar.txt", TEXT_AR, raw_dir=dirs["raw"])
    assert not index_is_current(dirs["raw"], dirs["index"])          # new file -> rebuild needed
    assert rebuild(dirs).documents == 2

    hits = VectorStore(path=dirs["index"], collection="test").search("سكر الدم", BagOfWordsEmbedder(), k=1)
    assert hits[0].metadata["source"] == "diabetes_ar.txt"           # new document is searchable


@pytest.mark.parametrize("raw, expected", [
    ("../../secret/evil.pdf", "evil.pdf"),
    ("a:b?.pdf", "a_b_.pdf"),
    ("دليل ضغط الدم.pdf", "دليل ضغط الدم.pdf"),
])
def test_safe_filename(raw, expected):
    assert safe_filename(raw) == expected
