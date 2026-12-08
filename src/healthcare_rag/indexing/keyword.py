"""Keyword (BM25) search over passages: the exact-word half of hybrid search.

Vector search matches meaning; BM25 matches the words themselves, which helps with exact terms,
numbers and names ("A1C", "140/90", a drug name) that an embedding can blur. Pure Python, no
extra dependency: the collection is a few hundred passages, so an index builds in milliseconds.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from healthcare_rag.ingestion.arabic import normalize_arabic

# numbers like 140/90, 2,300 or 7.5 stay one token; otherwise runs of letters/digits
TOKEN_RE = re.compile(r"\d+(?:[.,/]\d+)+|[^\W_]+")
ARABIC_RE = re.compile(r"[؀-ۿ]")
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")
_SUFFIXES = ("ها", "ان", "ات", "ون", "ين", "يه", "ه", "ي")

_STOP_EN = """a an and are as at be by can do does for from how i if in is it my of on or should that the
this to was what when where which who why will with you your""".split()
_STOP_AR = """في من على الى عن ما هي هو هل كم ماذا لماذا كيف متى التي الذي هذا هذه ان او مع كل
ثم قد لا لم لن بعد قبل عند بين""".split()


def _arabic_stem(token: str) -> str:
    """Light stemming: fold letter variants, drop the article and a common ending, so that
    "الأدوية" and "أدوية" (or "للسكري" and "السكري") count as the same word."""
    token = token.translate(_FOLD)
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            token = token[len(prefix):]
            break
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[:-len(suffix)]
            break
    return token


_STOP = set(_STOP_EN) | {_arabic_stem(w) for w in _STOP_AR}


def tokenize(text: str) -> list[str]:
    tokens = []
    for token in TOKEN_RE.findall(normalize_arabic(text).lower()):
        if ARABIC_RE.search(token):
            token = _arabic_stem(token)
        if token not in _STOP:
            tokens.append(token)
    return tokens


def matches(metadata: dict[str, Any], where: dict[str, Any] | None) -> bool:
    """The subset of Chroma's `where` filters that retrieval uses: equality, $in and $and."""
    if not where:
        return True
    for field, condition in where.items():
        if field == "$and":
            if not all(matches(metadata, part) for part in condition):
                return False
        elif isinstance(condition, dict):
            if "$in" not in condition or metadata.get(field) not in condition["$in"]:
                return False
        elif metadata.get(field) != condition:
            return False
    return True


class KeywordIndex:
    """BM25 (Okapi) over a fixed list of passages."""

    def __init__(self, ids: list[str], texts: list[str], metadatas: list[dict[str, Any]],
                 k1: float = 1.5, b: float = 0.75):
        self.ids, self.texts, self.metadatas = ids, texts, metadatas
        self.k1, self.b = k1, b
        # the document title is indexed with each passage, as it is for vector search
        self.counts = [Counter(tokenize(f'{m.get("title", "")} {t}')) for t, m in zip(texts, metadatas)]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0
        frequency = Counter(term for c in self.counts for term in c)
        n = len(self.counts)
        self.idf = {term: math.log(1 + (n - df + 0.5) / (df + 0.5)) for term, df in frequency.items()}

    def search(self, query: str, k: int = 5, where: dict[str, Any] | None = None) -> list[tuple[int, float]]:
        """(position, score) of the best k passages that share at least one word with the query."""
        terms = [t for t in dict.fromkeys(tokenize(query)) if t in self.idf]
        if not terms or k < 1:
            return []
        scored = []
        for i, counts in enumerate(self.counts):
            score = 0.0
            for term in terms:
                tf = counts.get(term, 0)
                if tf:
                    norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / (self.average or 1.0))
                    score += self.idf[term] * tf * (self.k1 + 1) / (tf + norm)
            if score > 0 and matches(self.metadatas[i], where):
                scored.append((i, score))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:k]
