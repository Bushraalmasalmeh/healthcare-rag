"""Data structures produced by ingestion and consumed by chunking."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Page:
    page_number: int          # 1-based. DOCX/TXT files without real pages use 1..n sections.
    text: str
    language: str = "unknown"  # "ar", "en", "mixed" or "unknown"

    @property
    def char_count(self) -> int:
        return len(self.text)


@dataclass
class Document:
    doc_id: str                # stable id: <slug of file name>-<first 8 chars of sha256>
    source: str                # path relative to the raw data folder (used for citations)
    file_type: str             # "pdf", "docx", "txt", "md"
    title: str
    language: str
    sha256: str
    pages: list[Page]
    warnings: list[str] = field(default_factory=list)
    ingested_at: str = ""

    @property
    def char_count(self) -> int:
        return sum(p.char_count for p in self.pages)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["char_count"] = self.char_count
        for page in data["pages"]:
            page["char_count"] = len(page["text"])
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Document":
        pages = [Page(page_number=p["page_number"], text=p["text"], language=p.get("language", "unknown"))
                 for p in data["pages"]]
        return cls(
            doc_id=data["doc_id"], source=data["source"], file_type=data["file_type"],
            title=data["title"], language=data["language"], sha256=data["sha256"],
            pages=pages, warnings=list(data.get("warnings", [])), ingested_at=data.get("ingested_at", ""),
        )
