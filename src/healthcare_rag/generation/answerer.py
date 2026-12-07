"""Retrieval-augmented answering: retrieve -> prompt -> LLM -> check citations and language."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Callable

from healthcare_rag import config
from healthcare_rag.ingestion.arabic import count_arabic
from healthcare_rag.retrieval import RetrievalResult, RetrievedChunk, Retriever

from .llm import ChatModel
from .prompts import DISCLAIMER, I_DONT_KNOW, build_messages, question_language
from .safety import EMERGENCY_NOTICE, detect_emergency

CITATION_RE = re.compile(r"\[\s*([0-9٠-٩]+)\s*\]")
# Small models sometimes wrap whole sentences in [...] by imitating the citation style
BRACKETED_TEXT_RE = re.compile(r"\[([^\[\]0-9٠-٩][^\[\]]*)\]")
ARABIC_INDIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
CJK_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")   # small multilingual models can drift into these
REFUSAL_MARKERS = ("i don't know", "i do not know", "لا أعرف", "لا اعرف")
NUMBER_RE = re.compile(r"\d+(?:[.,/]\d+)*")


def _numbers(text: str) -> set[str]:
    """Numbers in a text, normalized: Arabic-Indic digits -> ASCII, thousands commas removed."""
    text = CITATION_RE.sub(" ", text.translate(ARABIC_INDIC_DIGITS))
    return {re.sub(r"(?<=\d),(?=\d{3})", "", n) for n in NUMBER_RE.findall(text)}


def unsupported_numbers(answer_text: str, source_texts: list[str]) -> list[str]:
    """Numbers stated in the answer that appear in none of the sources (e.g. '170' when the source says 150)."""
    available = set().union(*(_numbers(t) for t in source_texts)) if source_texts else set()
    return sorted(n for n in _numbers(answer_text) if n not in available)


@dataclass
class Answer:
    question: str
    language: str
    text: str
    sources: list[RetrievedChunk]        # numbered sources shown to the model: [1] = sources[0]
    cited: list[int]                     # valid source numbers the answer cites (1-based)
    refused: bool                        # True when the assistant said it doesn't know
    retrieval: RetrievalResult
    warnings: list[str] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    emergency: bool = False              # question matched an emergency pattern

    @property
    def safety_notice(self) -> str | None:
        return EMERGENCY_NOTICE[self.language] if self.emergency else None

    @property
    def disclaimer(self) -> str:
        return DISCLAIMER[self.language]

    @property
    def cited_sources(self) -> list[tuple[int, RetrievedChunk]]:
        return [(n, self.sources[n - 1]) for n in self.cited]


def is_refusal(text: str) -> bool:
    """Only an answer that STARTS with "I don't know" is a refusal; a real answer that later
    mentions it must keep its sources."""
    start = re.sub(r"^[\s\-*•\[\]\d.]+", "", text.strip().lower())   # ignore leading bullets/citations
    return start.startswith(REFUSAL_MARKERS)


_ECHOED_REFUSAL_RE = re.compile(
    r"\s*(?:English|Arabic|الإنجليزية|العربية)?\s*:?\s*[\"“]?(?:"
    + "|".join(re.escape(s.rstrip(".")) for s in I_DONT_KNOW.values())
    + r")\.?[\"”]?\s*(?:\[\d+\])?", re.IGNORECASE)
_DANGLING_LABEL_RE = re.compile(r"\s*\b(?:English|Arabic)\s*:\s*$", re.IGNORECASE)


def strip_echoed_refusal(text: str) -> str:
    """Remove "I don't know…" sentences (and "English:"/"Arabic:" labels) that a small model
    sometimes appends to an otherwise real answer, copying them from the system prompt."""
    cleaned = _ECHOED_REFUSAL_RE.sub(" ", text)
    cleaned = _DANGLING_LABEL_RE.sub("", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def check_citations(text: str, n_sources: int) -> tuple[str, list[int], list[int]]:
    """Return (text without invalid markers, valid cited numbers in order, invalid numbers)."""
    valid, invalid = [], []

    def replace(match: re.Match) -> str:
        number = int(match.group(1).translate(ARABIC_INDIC_DIGITS))
        if 1 <= number <= n_sources:
            if number not in valid:
                valid.append(number)
            return f"[{number}]"
        invalid.append(number)
        return ""

    cleaned = BRACKETED_TEXT_RE.sub(r"\1", text)
    cleaned = CITATION_RE.sub(replace, cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip(), valid, invalid


class RAGAnswerer:
    def __init__(self, retriever: Retriever, llm: ChatModel):
        self.retriever = retriever
        self.llm = llm

    def warm_up(self) -> None:
        """Load everything into GPU memory before the first question (call once at startup)."""
        if hasattr(self.retriever, "warm_up"):
            self.retriever.warm_up()
        if hasattr(self.llm, "warm_up"):
            self.llm.warm_up()

    def answer(self, question: str, language_filter: str | None = None,
               on_token: Callable[[str], None] | None = None,
               on_notice: Callable[[str], None] | None = None, owner: int | None = None) -> Answer:
        """Answer a question. on_token receives the answer text as it streams (for UIs).

        If the question looks like an emergency, Answer.emergency is True and the urgent-care
        notice (Answer.safety_notice) is sent first: to on_notice when given (so a UI can show it
        separately), otherwise streamed through on_token. Answer.text holds only the answer.
        """
        start = time.perf_counter()
        language = question_language(question)
        emergency = detect_emergency(question)
        if emergency and on_notice:
            on_notice(EMERGENCY_NOTICE[language])
        elif emergency and on_token:
            on_token(EMERGENCY_NOTICE[language] + "\n\n")
        # owner: also search that person's private files (never anyone else's)
        mine = {"owner": owner} if owner is not None else {}
        retrieval = self.retriever.retrieve(question, language=language_filter, **mine)
        retrieved_at = time.perf_counter()
        timings = {"retrieval_s": retrieved_at - start}

        if not retrieval.found:
            # Nothing relevant: refuse without calling the LLM, so it cannot invent an answer.
            text = I_DONT_KNOW[language]
            if on_token:
                on_token(text)
            best = f"{retrieval.best_score:.3f}" if retrieval.best_score is not None else "n/a"
            timings["total_s"] = time.perf_counter() - start
            return Answer(question, language, text, [], [], True, retrieval,
                          [f"No passage passed the relevance cut-off (best {best} < {retrieval.min_score})."],
                          timings, emergency)

        pieces: list[str] = []
        for piece in self.llm.stream(build_messages(question, retrieval.chunks, language)):
            pieces.append(piece)
            if on_token:
                on_token(piece)
        timings["generation_s"] = time.perf_counter() - retrieved_at
        timings["total_s"] = time.perf_counter() - start

        return self._finalize(question, language, "".join(pieces), retrieval, timings, emergency)

    def _finalize(self, question: str, language: str, raw: str, retrieval: RetrievalResult,
                  timings: dict[str, float], emergency: bool = False) -> Answer:
        sources = retrieval.chunks
        text, cited, invalid = check_citations(raw, len(sources))
        warnings: list[str] = []
        refused = is_refusal(text)
        if refused:
            text = CITATION_RE.sub("", text).strip()   # a refusal cites nothing
        else:
            text = strip_echoed_refusal(text)

        if invalid:
            warnings.append(f"Removed citations to non-existent sources: {sorted(set(invalid))}.")
        if refused:
            cited = []
        elif not cited:
            warnings.append("The answer cites no sources; check it against the sources before relying on it.")
        elif max(sources[n - 1].score for n in cited) < config.LOW_CONFIDENCE_SCORE:
            warnings.append("Low confidence: the cited sources only weakly match the question; "
                            "check the answer against them.")
        if not refused:
            missing = unsupported_numbers(text, [c.text for c in sources])
            if missing:
                warnings.append(f"These numbers do not appear in the sources: {', '.join(missing)}. "
                                "Check them before relying on the answer.")
        if language == "ar" and count_arabic(text) < len(text) * 0.3:
            warnings.append("The question was in Arabic but the answer is mostly not Arabic.")
        if CJK_RE.search(text):
            warnings.append("The answer contains unexpected Chinese/Japanese/Korean characters.")

        return Answer(question, language, text, sources, cited, refused, retrieval, warnings, timings, emergency)
