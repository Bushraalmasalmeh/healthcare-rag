"""Token-aware, sentence-based chunker that keeps page numbers for citations.

Rules:
- Chunks are built from whole sentences/bullets (units.py); a sentence is only cut if it alone
  exceeds max_tokens.
- A chunk closes when the next unit would exceed max_tokens, at a heading, or at a page boundary
  once it is at least half full (keeps citations precise without creating tiny chunks).
- Consecutive chunks share ~overlap_tokens of whole sentences, so facts split across a boundary
  are still retrievable. No overlap is carried into a new heading section.
- A too-small final chunk is merged into the previous one.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from healthcare_rag.ingestion import Document
from healthcare_rag.ingestion.cleaning import detect_language

from .tokenizer import TokenCounter
from .units import split_units


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    source: str
    title: str
    language: str
    page_start: int
    page_end: int
    chunk_index: int
    text: str
    token_count: int

    @property
    def page_label(self) -> str:
        return str(self.page_start) if self.page_start == self.page_end else f"{self.page_start}-{self.page_end}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Chunk":
        return cls(**{k: data[k] for k in cls.__dataclass_fields__})


@dataclass
class _Unit:
    text: str
    page: int
    tokens: int
    is_heading: bool


class Chunker:
    def __init__(self, count_tokens: TokenCounter, max_tokens: int = 300,
                 overlap_tokens: int = 50, min_tokens: int = 60):
        if not 0 <= overlap_tokens < max_tokens:
            raise ValueError("overlap_tokens must be >= 0 and smaller than max_tokens")
        if not 0 < min_tokens <= max_tokens:
            raise ValueError("min_tokens must be > 0 and <= max_tokens")
        self.count = count_tokens
        self.max_tokens = max_tokens
        self.overlap_tokens = overlap_tokens
        self.min_tokens = min_tokens

    # ---- units -------------------------------------------------------------------------
    def _split_long(self, text: str) -> list[str]:
        """Cut a single over-long sentence into word windows of at most max_tokens."""
        if self.count(text) <= self.max_tokens:
            return [text]
        pieces, words = [], []
        for word in text.split():
            if words and self.count(" ".join(words + [word])) > self.max_tokens:
                pieces.append(" ".join(words))
                words = []
            words.append(word)
        if words:
            pieces.append(" ".join(words))
        return pieces

    def _units(self, document: Document) -> list[_Unit]:
        units = []
        for page in document.pages:
            for sentence in split_units(page.text):
                for piece in self._split_long(sentence):
                    units.append(_Unit(piece, page.page_number, self.count(piece), piece.startswith("## ")))
        return units

    def _overlap_from(self, units: list[_Unit]) -> list[_Unit]:
        carried, total = [], 0
        for unit in reversed(units[1:]):  # never carry the whole previous chunk
            if total + unit.tokens > self.overlap_tokens:
                break
            carried.insert(0, unit)
            total += unit.tokens
        return carried

    # ---- chunks ------------------------------------------------------------------------
    def chunk(self, document: Document) -> list[Chunk]:
        groups: list[tuple[list[_Unit], int]] = []   # (units, number of overlap units at the front)
        current: list[_Unit] = []
        carried = 0

        def size(units: list[_Unit]) -> int:
            return sum(u.tokens for u in units)

        for unit in self._units(document):
            if current:
                filled = size(current)
                heading_break = unit.is_heading and filled - size(current[:carried]) >= self.min_tokens
                page_break = unit.page != current[-1].page and filled >= self.max_tokens // 2
                too_big = filled + unit.tokens > self.max_tokens
                if heading_break or page_break or too_big:
                    groups.append((current, carried))
                    current = [] if heading_break else self._overlap_from(current)
                    while current and size(current) + unit.tokens > self.max_tokens:
                        current.pop(0)
                    carried = len(current)
            current.append(unit)
        if current:
            groups.append((current, carried))

        # merge a too-small last chunk into the previous one
        if len(groups) > 1:
            last_units, last_carried = groups[-1]
            new_units = last_units[last_carried:]
            prev_units, prev_carried = groups[-2]
            if size(new_units) < self.min_tokens and size(prev_units) + size(new_units) <= self.max_tokens * 1.25:
                groups[-2] = (prev_units + new_units, prev_carried)
                groups.pop()

        return [self._make_chunk(document, i, units) for i, (units, _) in enumerate(groups)]

    def _make_chunk(self, document: Document, index: int, units: list[_Unit]) -> Chunk:
        text = "\n".join(u.text for u in units)
        language = detect_language(text)
        return Chunk(
            chunk_id=f"{document.doc_id}::c{index:04d}",
            doc_id=document.doc_id,
            source=document.source,
            title=document.title,
            language=language if language != "unknown" else document.language,
            page_start=min(u.page for u in units),
            page_end=max(u.page for u in units),
            chunk_index=index,
            text=text,
            token_count=self.count(text),
        )
