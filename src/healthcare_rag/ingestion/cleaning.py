"""Language-independent cleaning plus the full per-document cleaning pipeline."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

from . import arabic

INVISIBLE_RE = re.compile(r"[\x00​﻿­؜‎‏‪-‮⁦-⁩]")
PRIVATE_USE_RE = re.compile(r"[-]")
BULLET_RE = re.compile(r"^\s*(?:[•●▪■◦‣∙·\-–*]|[-]|n(?=\s+\S))\s+")
PAGE_NUMBER_RE = re.compile(r"^\s*(?:page|صفحة)?\s*\d{1,3}(?:\s*(?:of|/|من)\s*\d{1,3})?\s*$", re.IGNORECASE)
HYPHEN_BREAK_RE = re.compile(r"([a-z])-\n([a-z])")


def basic_normalize(text: str) -> str:
    """NFKC fixes Arabic presentation forms, ligatures like 'ﬁ', non-breaking spaces, full-width chars."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("⁄", "/")  # NFKC turns "½" into "1⁄2" (fraction slash) -> "1/2"
    return INVISIBLE_RE.sub("", text)


def fix_hyphenation(text: str) -> str:
    """Join English words split across lines: 'pres-\\nsure' -> 'pressure'."""
    return HYPHEN_BREAK_RE.sub(r"\1\2", text)


def normalize_bullet(line: str) -> str:
    """Turn the many bullet glyphs (•, , and 'n' from Wingdings fonts) into '- '."""
    line = BULLET_RE.sub("- ", line, count=1)
    return PRIVATE_USE_RE.sub("", line)


def collapse_whitespace(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _edge_indexes(lines: list[str], edge: int) -> set[int]:
    """Indexes of the first/last `edge` non-empty lines: where headers, footers and page numbers live."""
    filled = [i for i, line in enumerate(lines) if line.strip()]
    return set(filled[:edge]) | set(filled[-edge:])


def remove_repeated_lines(pages: list[str], min_pages: int = 3, ratio: float = 0.6, edge: int = 3) -> list[str]:
    """Drop page numbers and headers/footers that repeat at the top/bottom of most pages.

    Only edge lines are considered, so repeated *content* (e.g. "1 cup fat-free milk" in a
    weekly menu table) is kept.
    """
    split_pages = [page.split("\n") for page in pages]
    repeated: set[str] = set()
    if len(pages) >= min_pages:
        counts = Counter()
        for lines in split_pages:
            counts.update({lines[i].strip() for i in _edge_indexes(lines, edge) if len(lines[i].strip()) <= 80})
        threshold = max(min_pages, int(len(pages) * ratio))
        repeated = {line for line, n in counts.items() if n >= threshold}

    cleaned = []
    seen: set[str] = set()  # keep the FIRST copy of a repeated line so its information survives once
    for lines in split_pages:
        edges = _edge_indexes(lines, edge)
        kept = []
        for i, line in enumerate(lines):
            key = line.strip()
            if i in edges and PAGE_NUMBER_RE.match(line):
                continue
            if i in edges and key in repeated:
                if key in seen:
                    continue
                seen.add(key)
            kept.append(line)
        cleaned.append("\n".join(kept))
    return cleaned


def detect_language(text: str) -> str:
    """'ar', 'en', 'mixed' or 'unknown' from the ratio of Arabic to Latin letters."""
    ar = arabic.count_arabic(text)
    latin = len(arabic.LATIN_LETTER_RE.findall(text))
    total = ar + latin
    if total < 20:
        return "unknown"
    share = ar / total
    if share >= 0.7:
        return "ar"
    if share <= 0.3:
        return "en"
    return "mixed"


def clean_pages(raw_pages: list[str]) -> tuple[list[str], list[str]]:
    """Run the full cleaning pipeline over a document's pages. Returns (pages, warnings)."""
    warnings: list[str] = []
    pages = [basic_normalize(p) for p in raw_pages]

    ligature_hits = sum(len(arabic.LIGATURE_NAME_RE.findall(p)) for p in pages)
    if ligature_hits:
        pages = ["\n".join(arabic.repair_ligature_glyph_names(l) for l in p.split("\n")) for p in pages]
        warnings.append(f"Repaired {ligature_hits} Arabic lam-alef ligatures exported as glyph names; "
                        "some word order around them may be imperfect")

    all_lines = [line for p in pages for line in p.split("\n")]
    if arabic.is_visual_order(all_lines):
        pages = ["\n".join(arabic.fix_visual_line(l) if arabic.is_arabic_line(l) else l
                           for l in p.split("\n")) for p in pages]
        warnings.append("Arabic text was extracted in visual (reversed) word order and was re-ordered")

    pages = [arabic.normalize_arabic(p) for p in pages]
    pages = [fix_hyphenation(p) for p in pages]
    pages = ["\n".join(normalize_bullet(l) for l in p.split("\n")) for p in pages]
    pages = remove_repeated_lines(pages)
    pages = [collapse_whitespace(p) for p in pages]

    empty = sum(1 for p in pages if len(p) < 20)
    if empty:
        warnings.append(f"{empty} of {len(pages)} pages have no extractable text "
                        "(image-only/scanned pages need OCR)")
    leftover = sum(len(re.findall(r"[ﭐ-﷿ﹰ-﻿]", p)) for p in pages)
    if leftover:
        warnings.append(f"{leftover} Arabic presentation-form characters could not be normalized")
    return pages, warnings
