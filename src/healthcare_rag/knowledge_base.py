"""The knowledge base as a whole: which documents are loaded, adding uploads, rebuilding the index.

Used by the chat UI (upload button) and scripts/update_index.py (run.bat). The index remembers a
fingerprint of the source files and settings it was built from, so it is rebuilt only when
documents are added, removed or changed.
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from healthcare_rag import config
from healthcare_rag.chunking import chunk_documents, default_chunker, save_chunks
from healthcare_rag.chunking.chunker import Chunker
from healthcare_rag.indexing import Embedder, VectorStore
from healthcare_rag.ingestion import ingest_directory, ingest_file
from healthcare_rag.ingestion.loaders import SUPPORTED_EXTENSIONS
from healthcare_rag.ingestion.pipeline import MANIFEST_NAME, find_source_files

STATE_NAME = "index_state.json"


@dataclass
class UploadResult:
    filename: str
    status: str                      # "added" | "duplicate" | "rejected"
    message: str
    warnings: list[str] = field(default_factory=list)


@dataclass
class RebuildSummary:
    documents: int
    chunks: int
    seconds: float
    warnings: dict[str, list[str]]   # source -> warnings


# ---- fingerprint ----------------------------------------------------------------------------
def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_fingerprint(raw_dir: Path = config.DATA_RAW_DIR) -> str:
    """Changes when any document or any index-relevant setting changes."""
    h = hashlib.sha256()
    for path in find_source_files(raw_dir):
        h.update(f"{path.relative_to(raw_dir).as_posix()}:{_sha256(path)}\n".encode())
    h.update(f"{config.EMBEDDING_MODEL}|{config.CHUNK_MAX_TOKENS}|{config.CHUNK_OVERLAP_TOKENS}|"
             f"{config.CHUNK_MIN_TOKENS}".encode())
    return h.hexdigest()


def index_is_current(raw_dir: Path = config.DATA_RAW_DIR, index_dir: Path = config.VECTORSTORE_DIR) -> bool:
    state_file = index_dir / STATE_NAME
    if not state_file.exists():
        return False
    state = json.loads(state_file.read_text(encoding="utf-8"))
    return state.get("fingerprint") == source_fingerprint(raw_dir)


# ---- documents --------------------------------------------------------------------------------
def list_documents(processed_dir: Path = config.DATA_PROCESSED_DIR) -> list[dict]:
    manifest = processed_dir / MANIFEST_NAME
    return json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else []


def safe_filename(name: str) -> str:
    """Keep only the base name; replace characters Windows does not allow."""
    name = re.split(r"[\\/]", name)[-1]   # not Path().name: on Windows "a:b.pdf" would lose "a:" as a drive
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name).strip(" .")
    return name or "document"


def save_upload(filename: str, data: bytes, raw_dir: Path = config.DATA_RAW_DIR) -> UploadResult:
    """Check an uploaded file and copy it into the raw folder if it has usable text.

    Does not rebuild the index; call rebuild_knowledge_base afterwards (once for many uploads).
    """
    name = safe_filename(filename)
    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        return UploadResult(name, "rejected",
                            f"Unsupported file type '{suffix or 'none'}'. Use PDF, DOCX, TXT or MD.")

    digest = hashlib.sha256(data).hexdigest()
    for existing in find_source_files(raw_dir):
        if _sha256(existing) == digest:
            return UploadResult(name, "duplicate", f"Already in the knowledge base as '{existing.name}'.")

    # Check the file can actually be read before adding it (e.g. scanned PDFs have no text).
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        probe = Path(tmp) / name
        probe.write_bytes(data)
        try:
            document = ingest_file(probe, Path(tmp))
        except Exception as exc:
            return UploadResult(name, "rejected", f"Could not read the file: {exc}")
    if document is None:
        return UploadResult(name, "rejected",
                            "No text could be extracted (probably a scanned/image-only document; OCR is not supported).")

    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / name
    counter = 2
    while target.exists():  # same name, different content: keep both
        target = raw_dir / f"{Path(name).stem} ({counter}){suffix}"
        counter += 1
    target.write_bytes(data)
    return UploadResult(target.name, "added",
                        f"{len(document.pages)} pages, language: {document.language}", document.warnings)


# ---- rebuild ------------------------------------------------------------------------------------
def rebuild_knowledge_base(embedder: Embedder, store: VectorStore | None = None,
                           chunker: Chunker | None = None,
                           raw_dir: Path = config.DATA_RAW_DIR,
                           processed_dir: Path = config.DATA_PROCESSED_DIR,
                           index_dir: Path = config.VECTORSTORE_DIR) -> RebuildSummary:
    """Ingest -> chunk -> embed -> index everything in raw_dir, then record the fingerprint."""
    start = time.perf_counter()
    store = store or VectorStore(path=index_dir)
    documents = ingest_directory(raw_dir, processed_dir)
    chunks = chunk_documents(documents, chunker or default_chunker())
    save_chunks(chunks, processed_dir / "chunks.jsonl")
    count = store.rebuild(chunks, embedder)

    index_dir.mkdir(parents=True, exist_ok=True)
    (index_dir / STATE_NAME).write_text(json.dumps({
        "fingerprint": source_fingerprint(raw_dir), "documents": len(documents), "chunks": count,
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }, indent=2), encoding="utf-8")
    return RebuildSummary(len(documents), count, time.perf_counter() - start,
                          {d.source: d.warnings for d in documents if d.warnings})
