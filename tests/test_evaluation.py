import json

import pytest

from healthcare_rag import config
from healthcare_rag.evaluation.metrics import (fact_found, fact_recall, first_relevant_rank, load_questions,
                                               normalize, split_sentences, threshold_sweep)


def test_normalize_numbers_digits_and_arabic():
    assert normalize("2,300 MG") == "2300 mg"
    assert normalize("١٢٠/٨٠") == "120/80"
    assert normalize("الأنسولينُ") == "الأنسولين"


def test_fact_matching_with_alternatives():
    assert fact_found("DASH uses 2,300 mg of sodium", "2300")
    assert fact_found("Get the test twice a year", "two times|twice")
    assert not fact_found("Get the test once a year", "two times|twice")
    assert fact_recall("80 to 130", ["80", "130"]) == 1.0
    assert fact_recall("below 130", ["80", "130"]) == 0.5
    assert fact_recall("anything", []) is None


def test_first_relevant_rank():
    assert first_relevant_rank(["a.pdf", "b.pdf", "a.pdf"], ["b.pdf"]) == 2
    assert first_relevant_rank(["a.pdf"], ["b.pdf"]) is None


def test_split_sentences_drops_citation_only_fragments():
    text = "The A1C goal is below 7 [1]. It may differ.\n- Ask your doctor what your goal is [1].\n[2]"
    assert split_sentences(text) == ["The A1C goal is below 7 [1].", "It may differ.",
                                     "Ask your doctor what your goal is [1]."]
    assert split_sentences("Yes [1].\n[2]") == []                    # one word / citation only
    assert split_sentences("170 minutes [1]") == ["170 minutes [1]"]  # short but numeric: must be checked


def test_threshold_sweep():
    rows = [
        {"category": "answerable", "expected_sources": ["a.pdf"], "candidates": [("a.pdf", 0.9), ("b.pdf", 0.05)]},
        {"category": "answerable", "expected_sources": ["c.pdf"], "candidates": [("b.pdf", 0.3), ("c.pdf", 0.08)]},
        {"category": "unanswerable", "expected_sources": [], "candidates": [("b.pdf", 0.04)]},
    ]
    low, high = threshold_sweep(rows, [0.01, 0.1], top_k=5)
    assert low == {"threshold": 0.01, "answerable_hit_rate": 1.0, "unanswerable_reject_rate": 0.0, "balanced": 0.5}
    assert high["answerable_hit_rate"] == 0.5 and high["unanswerable_reject_rate"] == 1.0


def test_load_questions_validates(tmp_path):
    good = tmp_path / "q.jsonl"
    good.write_text(json.dumps({"id": "1", "question": "q", "language": "en", "category": "answerable",
                                "expected_sources": ["a.pdf"], "expected_facts": ["x"]}) + "\n", encoding="utf-8")
    assert load_questions(good)[0].id == "1"

    bad = tmp_path / "bad.jsonl"
    bad.write_text(json.dumps({"id": "2", "question": "q", "language": "en", "category": "answerable"}) + "\n",
                   encoding="utf-8")
    with pytest.raises(ValueError):
        load_questions(bad)


def test_shipped_question_set_is_valid():
    questions = load_questions(config.BASE_DIR / "evaluation" / "questions.jsonl")
    assert len({q.id for q in questions}) == len(questions)
    assert {q.category for q in questions} == {"answerable", "unanswerable", "emergency"}
    assert {q.language for q in questions} == {"en", "ar"}
