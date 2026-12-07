"""Private files: documents one person adds for their own questions only.

They are kept apart from the shared library on purpose:
  - files live in data/private/<user id>/, never under data/raw, so the shared ingestion and
    index rebuild never pick them up;
  - their passages go into a separate vector collection, tagged with the owner's user id, so a
    shared rebuild cannot delete them and a search for someone else cannot return them.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from healthcare_rag import config
from healthcare_rag.chunking import default_chunker
from healthcare_rag.chunking.chunker import Chunker
from healthcare_rag.ingestion import ingest_file
from healthcare_rag.ingestion.pipeline import find_source_files
from healthcare_rag.knowledge_base import UploadResult, save_upload

MANIFEST = "manifest.json"
MAX_PRIVATE_FILES = 20


def _folder(root: Path, owner: int) -> Path:
    return root / str(int(owner))


def list_private(root: Path, owner: int) -> list[dict]:
    manifest = _folder(root, owner) / MANIFEST
    return json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else []


def _save_manifest(root: Path, owner: int, entries: list[dict]) -> None:
    folder = _folder(root, owner)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / MANIFEST).write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")


def private_file(root: Path, owner: int, doc_id: str) -> Path | None:
    """The stored file for one of this person's documents, or None if it is not theirs."""
    for entry in list_private(root, owner):
        if entry["doc_id"] == doc_id:
            path = _folder(root, owner) / entry["source"]
            return path if path.is_file() else None
    return None


def add_private(root: Path, owner: int, filename: str, data: bytes, store, embedder,
                chunker: Chunker | None = None, shared_raw: Path = config.DATA_RAW_DIR) -> UploadResult:
    """Check, store and index one file for one person. Nothing is added to the shared library."""
    entries = list_private(root, owner)
    if len(entries) >= MAX_PRIVATE_FILES:
        return UploadResult(filename, "rejected", f"You already have {MAX_PRIVATE_FILES} private files. Remove one first.")
    digest = hashlib.sha256(data).hexdigest()
    if shared_raw.is_dir():
        for shared in find_source_files(shared_raw):
            if hashlib.sha256(shared.read_bytes()).hexdigest() == digest:
                return UploadResult(filename, "duplicate", f"Already in the shared documents as '{shared.name}'.")

    folder = _folder(root, owner)
    result = save_upload(filename, data, raw_dir=folder)     # type, duplicate and readable-text checks
    if result.status != "added":
        return result
    path = folder / result.filename
    try:
        document = ingest_file(path, folder)
        chunks = (chunker or default_chunker()).chunk(document) if document else []
        if not chunks:
            raise ValueError("no text passages could be made from it")
        store.add_private(chunks, embedder, owner)
    except Exception as exc:
        path.unlink(missing_ok=True)
        return UploadResult(result.filename, "rejected", f"Could not index the file: {exc}")

    entries.append({"doc_id": document.doc_id, "source": document.source, "title": document.title,
                    "language": document.language, "pages": len(document.pages), "warnings": document.warnings,
                    "added": time.strftime("%Y-%m-%d %H:%M:%S")})
    _save_manifest(root, owner, entries)
    return result


def remove_private(root: Path, owner: int, doc_id: str, store) -> bool:
    """Delete one of this person's files and its passages. False if it is not theirs."""
    entries = list_private(root, owner)
    entry = next((e for e in entries if e["doc_id"] == doc_id), None)
    if entry is None:
        return False
    store.delete_private(owner, doc_id)
    (_folder(root, owner) / entry["source"]).unlink(missing_ok=True)
    _save_manifest(root, owner, [e for e in entries if e["doc_id"] != doc_id])
    return True
