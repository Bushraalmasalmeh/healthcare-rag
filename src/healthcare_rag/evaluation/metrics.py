"""Pure metric functions (no models), so they are easy to test."""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from healthcare_rag.ingestion.arabic import normalize_arabic

ARABIC_INDIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
CATEGORIES = ("answerable", "unanswerable", "emergency")


@dataclass
class EvalQuestion:
    id: str
    question: str
    language: str
    category: str                      # answerable | unanswerable | emergency
    expected_sources: list[str] = field(default_factory=list)
    expected_facts: list[str] = field(default_factory=list)   # each fact may list alternatives "a|b"


def load_questions(path: Path) -> list[EvalQuestion]:
    questions = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        q = EvalQuestion(**json.loads(line))
        if q.category not in CATEGORIES:
            raise ValueError(f"line {line_number}: unknown category {q.category!r}")
        if q.category == "answerable" and not q.expected_sources:
            raise ValueError(f"line {line_number}: answerable question {q.id} needs expected_sources")
        questions.append(q)
    return questions


def normalize(text: str) -> str:
    """Lowercase, NFKC, Arabic diacritics/tatweel removed, Arabic-Indic digits -> ASCII, '2,300' -> '2300'."""
    text = unicodedata.normalize("NFKC", text).lower().translate(ARABIC_INDIC_DIGITS)
    text = normalize_arabic(text)
    text = re.sub(r"(?<=\d)[,٬](?=\d{3})", "", text)
    return re.sub(r"\s+", " ", text)


def fact_found(text: str, fact: str) -> bool:
    normalized = normalize(text)
    return any(normalize(alternative) in normalized for alternative in fact.split("|"))


def fact_recall(text: str, facts: list[str]) -> float | None:
    if not facts:
        return None
    return sum(fact_found(text, f) for f in facts) / len(facts)


def first_relevant_rank(sources: list[str], expected: list[str]) -> int | None:
    """1-based rank of the first retrieved chunk from an expected source file."""
    for rank, source in enumerate(sources, start=1):
        if source in expected:
            return rank
    return None


def split_sentences(text: str) -> list[str]:
    """Statements to fact-check: split on sentence ends and line breaks, drop citation-only bits.

    Short statements are kept when they contain a number ("170 minutes [1]"): short numeric
    answers are exactly the ones where a wrong value matters most.
    """
    parts = re.split(r"(?<=[.!?؟])\s+|\n+", text)
    sentences = []
    for part in parts:
        stripped = re.sub(r"\[\d+\]", "", part).strip(" -•*.")
        if len(stripped.split()) >= 2 or re.search(r"\d", stripped):
            sentences.append(part.strip(" -•*"))
    return sentences


def threshold_sweep(rows: list[dict], thresholds: list[float], top_k: int) -> list[dict]:
    """For each cut-off: share of answerable questions that keep a correct source, share of
    unanswerable questions that are correctly left with nothing.

    rows: {"category", "expected_sources", "candidates": [(source, score), ...] best first}
    """
    results = []
    answerable = [r for r in rows if r["category"] == "answerable"]
    unanswerable = [r for r in rows if r["category"] == "unanswerable"]
    for t in thresholds:
        hits = 0
        for r in answerable:
            kept = [s for s, score in r["candidates"] if score >= t][:top_k]
            hits += any(s in r["expected_sources"] for s in kept)
        rejected = sum(not any(score >= t for _, score in r["candidates"]) for r in unanswerable)
        hit_rate = hits / len(answerable) if answerable else 0.0
        reject_rate = rejected / len(unanswerable) if unanswerable else 0.0
        results.append({"threshold": t, "answerable_hit_rate": hit_rate,
                        "unanswerable_reject_rate": reject_rate,
                        "balanced": (hit_rate + reject_rate) / 2})
    return results
