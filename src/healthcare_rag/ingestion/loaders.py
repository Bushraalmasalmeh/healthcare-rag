"""File loaders: turn a file into a list of raw page texts plus a title.

Each loader returns (pages, title). Cleaning happens later in cleaning.py / arabic.py.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

logger = logging.getLogger(__name__)

LoaderResult = tuple[list[str], str]


def load_pdf(path: Path) -> LoaderResult:
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        reader.decrypt("")  # many "encrypted" PDFs only restrict editing, with an empty password
    pages: list[str] = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            pages.append(page.extract_text() or "")
        except Exception as exc:  # one broken page should not lose the whole document
            logger.warning("%s page %d: extraction failed (%s)", path.name, number, exc)
            pages.append("")
    title = ""
    if reader.metadata is not None and reader.metadata.title:
        title = str(reader.metadata.title).strip()
    return pages, title


def _docx_blocks(document: docx.document.Document):
    """Yield paragraphs and tables in reading order."""
    if hasattr(document, "iter_inner_content"):  # python-docx >= 1.0
        yield from document.iter_inner_content()
    else:
        yield from document.paragraphs
        yield from document.tables


def load_docx(path: Path) -> LoaderResult:
    document = docx.Document(str(path))
    lines: list[str] = []
    for block in _docx_blocks(document):
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if not text:
                continue
            style = (block.style.name or "") if block.style is not None else ""
            lines.append(f"## {text}" if style.lower().startswith(("heading", "title")) else text)
        elif isinstance(block, Table):
            for row in block.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                # merged cells repeat their text; drop consecutive duplicates
                deduped = [c for i, c in enumerate(cells) if c and (i == 0 or c != cells[i - 1])]
                if deduped:
                    lines.append(" | ".join(deduped))
    title = (document.core_properties.title or "").strip()
    return ["\n".join(lines)], title


def load_text(path: Path) -> LoaderResult:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1256", "latin-1"):  # cp1256 = Windows Arabic
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    # form feed (\f) is a page break in exported text files
    pages = [p for p in text.split("\f")] or [""]
    return pages, ""


LOADERS: dict[str, Callable[[Path], LoaderResult]] = {
    ".pdf": load_pdf,
    ".docx": load_docx,
    ".txt": load_text,
    ".md": load_text,
}

SUPPORTED_EXTENSIONS = frozenset(LOADERS)


def load_file(path: Path) -> LoaderResult:
    loader = LOADERS.get(path.suffix.lower())
    if loader is None:
        raise ValueError(f"Unsupported file type: {path.suffix} ({path.name})")
    return loader(path)
