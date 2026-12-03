"""Split cleaned page text into sentence-level units that chunks are built from.

PDF text has one line per *visual* line, so lines are first re-joined into paragraphs, then
split into sentences. Bullets ("- ") and headings ("## ") always start a new unit.
"""
from __future__ import annotations

import re

# Sentence end: . ! ? or Arabic question mark ؟, followed by whitespace.
# Not split inside numbers ("2.5") because those have no whitespace after the dot.
SENTENCE_END_RE = re.compile(r"(?<=[.!?؟])\s+(?=\S)")
ABBREVIATIONS = ("e.g.", "i.e.", "Dr.", "Mr.", "Mrs.", "Ms.", "vs.", "etc.", "approx.", "No.")


def _split_sentences(paragraph: str) -> list[str]:
    parts = SENTENCE_END_RE.split(paragraph)
    sentences: list[str] = []
    for part in parts:
        if sentences and sentences[-1].endswith(ABBREVIATIONS):
            sentences[-1] = f"{sentences[-1]} {part}"
        else:
            sentences.append(part)
    return [s.strip() for s in sentences if s.strip()]


def split_units(text: str) -> list[str]:
    units: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            units.extend(_split_sentences(" ".join(buffer)))
            buffer.clear()

    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            flush()
        elif line.startswith("## "):
            flush()
            units.append(line)
        elif line.startswith("- "):
            flush()
            buffer.append(line)  # following lines without "- " continue this bullet
        else:
            buffer.append(line)
    flush()
    return units
