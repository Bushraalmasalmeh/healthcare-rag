"""Arabic-specific text repair for PDF extraction.

Problems seen in real Arabic health PDFs (see tests/test_arabic.py for examples):
1. Presentation-form letters (U+FB50-U+FEFF)            -> fixed by NFKC in cleaning.basic_normalize
2. Lam-alef ligatures exported as glyph names, e.g.
   "/نه ... lamalefhamzaaboveisolatedarabi"             -> repair_ligature_glyph_names
3. Visual (reversed) word order: ".وحدك لست فأنت"         -> is_visual_order + fix_visual_line
4. Tatweel (ـ) stretching and stray/doubled diacritics -> normalize_arabic
"""
from __future__ import annotations

import re

AR_LETTERS = "ء-يٮ-ۓۺ-ۿ"
ARABIC_LETTER_RE = re.compile(f"[{AR_LETTERS}]")
LATIN_LETTER_RE = re.compile(r"[A-Za-z]")

# Harakat, Quranic marks, superscript alef
DIACRITICS_RE = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۜ۟-۪ۨ-ۭ]")
TATWEEL_RE = re.compile("ـ+")

# Glyph names some PDF fonts emit instead of the lam-alef ligature character
LIGATURE_NAME_RE = re.compile(
    r"lamalef(hamzaabove|hamzabelow|maddaabove)?(?:isolated|final)arabic?", re.IGNORECASE
)
LIGATURES = {"": "لا", "hamzaabove": "لأ", "hamzabelow": "لإ", "maddaabove": "لآ"}
# In the same PDFs the ligature's real position is marked by "/" right before an Arabic letter
LIGATURE_SLOT_RE = re.compile(f"/(?=[{AR_LETTERS}])")

_EDGE_PUNCT = ".:!"
_MIRROR = str.maketrans("()[]{}<>«»", ")(][}{><»«")


def count_arabic(text: str) -> int:
    return len(ARABIC_LETTER_RE.findall(text))


def is_arabic_line(line: str) -> bool:
    arabic = count_arabic(line)
    return arabic >= 3 and arabic > len(LATIN_LETTER_RE.findall(line))


def repair_ligature_glyph_names(line: str) -> str:
    """Replace glyph-name ligatures with real letters, placed at the "/" slot when present."""
    names = [LIGATURES[(m.group(1) or "").lower()] for m in LIGATURE_NAME_RE.finditer(line)]
    if not names:
        return line
    line = LIGATURE_NAME_RE.sub("", line)
    slots = iter(names)
    line = LIGATURE_SLOT_RE.sub(lambda _m: next(slots, names[-1]), line)
    line = re.sub(r"\(\s*\)", "", line)        # "( )" left behind when the name was in brackets
    return re.sub(r"[ \t]{2,}", " ", line).strip()


def is_visual_order(lines: list[str]) -> bool:
    """Detect text extracted in visual (right-to-left reversed) word order.

    In correct (logical) order Arabic lines END with "." or ":"; in visual order the
    sentence-final punctuation shows up at the START of the line (".وحدك لست فأنت").
    """
    arabic_lines = [line.strip() for line in lines if is_arabic_line(line)]
    starts = sum(1 for line in arabic_lines if line[:1] in _EDGE_PUNCT)
    ends = sum(1 for line in arabic_lines if line[-1:] in _EDGE_PUNCT + "؟")
    return starts >= 2 and starts > ends


def _split_edge_punctuation(token: str) -> list[str]:
    lead, trail = "", ""
    while token and token[0] in _EDGE_PUNCT:
        lead, token = lead + token[0], token[1:]
    while token and token[-1] in _EDGE_PUNCT:
        trail, token = token[-1] + trail, token[:-1]
    return [t for t in (lead, token, trail) if t]


def _is_ltr(token: str) -> bool:
    return not ARABIC_LETTER_RE.search(token) and bool(re.search(r"[A-Za-z0-9]", token))


def fix_visual_line(line: str) -> str:
    """Reverse word order of a visually-ordered Arabic line, keeping LTR runs (numbers, English) intact."""
    tokens: list[str] = []
    for raw in line.split():
        tokens.extend(_split_edge_punctuation(raw))

    units: list[str] = []
    ltr_run: list[str] = []
    for token in tokens:
        if _is_ltr(token):
            ltr_run.append(token)
            continue
        if ltr_run:
            units.append(" ".join(ltr_run))
            ltr_run = []
        units.append(token.translate(_MIRROR))
    if ltr_run:
        units.append(" ".join(ltr_run))

    text = " ".join(reversed(units))
    text = re.sub(r"\s+([.:!،؛؟)\]}»])", r"\1", text)   # no space before closing punctuation
    text = re.sub(r"([(\[{«])\s+", r"\1", text)          # no space after opening bracket
    return text


def normalize_arabic(text: str) -> str:
    """Remove tatweel and diacritics. Letters themselves (alef/ya forms) are kept as written."""
    text = TATWEEL_RE.sub("", text)
    return DIACRITICS_RE.sub("", text)
