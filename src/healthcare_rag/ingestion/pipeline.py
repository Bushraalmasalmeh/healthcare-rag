"""Ingest every supported file in a folder into cleaned Document JSON files."""
from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .cleaning import clean_pages, detect_language
from .loaders import SUPPORTED_EXTENSIONS, load_file
from .models import Document, Page

logger = logging.getLogger(__name__)

MANIFEST_NAME = "manifest.json"


def _slug(name: str) -> str:
    slug = re.sub(r"[^\w]+", "-", name.lower()).strip("-")
    return slug[:60] or "document"


def _document_language(pages: list[Page]) -> str:
    weights = Counter()
    for page in pages:
        if page.language != "unknown":
            weights[page.language] += page.char_count
    if not weights:
        return "unknown"
    languages = [lang for lang, _ in weights.most_common()]
    if "ar" in languages and "en" in languages:
        minority = min(weights["ar"], weights["en"]) / sum(weights.values())
        if minority >= 0.2:
            return "mixed"
    return languages[0]


def ingest_file(path: Path, raw_root: Path) -> Document | None:
    """Load, clean and describe one file. Returns None if it has no usable text."""
    data = path.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    raw_pages, meta_title = load_file(path)
    cleaned, warnings = clean_pages(raw_pages)

    pages = [Page(page_number=i, text=text, language=detect_language(text))
             for i, text in enumerate(cleaned, start=1) if text]
    if not pages:
        logger.warning("Skipping %s: no extractable text (scanned document? needs OCR)", path.name)
        return None

    return Document(
        doc_id=f"{_slug(path.stem)}-{sha256[:8]}",
        source=path.relative_to(raw_root).as_posix(),
        file_type=path.suffix.lower().lstrip("."),
        title=meta_title or path.stem,
        language=_document_language(pages),
        sha256=sha256,
        pages=pages,
        warnings=warnings,
        ingested_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


def find_source_files(input_dir: Path) -> list[Path]:
    return sorted(p for p in input_dir.rglob("*")
                  if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS and not p.name.startswith("."))


def ingest_directory(input_dir: Path, output_dir: Path) -> list[Document]:
    """Ingest all files, write one JSON per document plus manifest.json. Re-running replaces old output."""
    output_dir.mkdir(parents=True, exist_ok=True)
    for old in output_dir.glob("*.json"):
        old.unlink()

    documents: list[Document] = []
    seen_hashes: dict[str, str] = {}
    for path in find_source_files(input_dir):
        try:
            doc = ingest_file(path, input_dir)
        except Exception as exc:  # keep going; report the bad file
            logger.error("Failed to ingest %s: %s", path.name, exc)
            continue
        if doc is None:
            continue
        if doc.sha256 in seen_hashes:
            logger.warning("Skipping %s: duplicate of %s", doc.source, seen_hashes[doc.sha256])
            continue
        seen_hashes[doc.sha256] = doc.source
        (output_dir / f"{doc.doc_id}.json").write_text(
            json.dumps(doc.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        documents.append(doc)

    manifest = [{
        "doc_id": d.doc_id, "source": d.source, "title": d.title, "language": d.language,
        "pages": len(d.pages), "chars": d.char_count, "warnings": d.warnings,
    } for d in documents]
    (output_dir / MANIFEST_NAME).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return documents


def load_processed(output_dir: Path) -> list[Document]:
    """Read back ingested documents (used by the chunking step)."""
    return [Document.from_dict(json.loads(p.read_text(encoding="utf-8")))
            for p in sorted(output_dir.glob("*.json")) if p.name != MANIFEST_NAME]
