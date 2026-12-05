"""Usage logging must never store question or answer text unless explicitly enabled."""
import json
from datetime import date, timedelta

from healthcare_rag.generation import RAGAnswerer
from healthcare_rag.monitoring import QueryLogger, read_records, summarize, warning_code

from test_generation import SOURCES, FakeLLM, FakeRetriever

QUESTION = "My father, Ahmad, age 67, has BP 150/95. How much sodium per day?"


def answer_for(question, reply="DASH limits sodium to 2,300 mg per day [1].", sources=SOURCES):
    return RAGAnswerer(FakeRetriever(sources), FakeLLM(reply)).answer(question)


def test_log_contains_no_question_or_answer_text(tmp_path):
    logger = QueryLogger(log_dir=tmp_path, enabled=True, log_questions=False)
    logger.log(answer_for(QUESTION), channel="api")

    raw = "".join(p.read_text(encoding="utf-8") for p in tmp_path.glob("queries-*.jsonl"))
    for private in ("Ahmad", "150/95", "father", "sodium", "2,300"):
        assert private not in raw
    record = json.loads(raw)
    assert record["question_chars"] == len(QUESTION)
    assert record["channel"] == "api" and record["citations"] == 1 and record["refused"] is False
    assert len(record["question_id"]) == 16


def test_question_text_only_when_opted_in(tmp_path):
    QueryLogger(log_dir=tmp_path, enabled=True, log_questions=True).log(answer_for(QUESTION), channel="ui")
    assert read_records(tmp_path)[0]["question"] == QUESTION


def test_question_id_is_stable_and_keyed(tmp_path):
    a = QueryLogger(log_dir=tmp_path / "a")
    b = QueryLogger(log_dir=tmp_path / "b")
    assert a.question_id("What is  DASH?") == a.question_id("what is dash?")   # normalized
    assert a.question_id("What is DASH?") != b.question_id("What is DASH?")    # different secret key


def test_disabled_logger_writes_nothing(tmp_path):
    QueryLogger(log_dir=tmp_path, enabled=False).log(answer_for(QUESTION), channel="ui")
    assert not list(tmp_path.glob("queries-*"))


def test_old_logs_are_deleted(tmp_path):
    old = tmp_path / f"queries-{(date.today() - timedelta(days=100)).isoformat()}.jsonl"
    recent = tmp_path / f"queries-{(date.today() - timedelta(days=5)).isoformat()}.jsonl"
    old.write_text("{}\n", encoding="utf-8")
    recent.write_text("{}\n", encoding="utf-8")
    QueryLogger(log_dir=tmp_path, enabled=True, retention_days=90).log(answer_for("q"), channel="ui")
    assert not old.exists() and recent.exists()


def test_summary(tmp_path):
    logger = QueryLogger(log_dir=tmp_path, enabled=True)
    logger.log(answer_for("How much sodium?"), channel="ui")
    logger.log(answer_for("How much sodium?"), channel="api")
    logger.log(answer_for("Broken arm?", sources=[]), channel="ui")
    logger.log(answer_for("Salt?", reply="Limit sodium to 3,000 mg [1]."), channel="ui")

    s = summarize(read_records(tmp_path))
    assert s["questions"] == 4
    assert s["by_channel"] == {"ui": 3, "api": 1}
    assert s["refused_pct"] == 25.0
    assert s["warning_counts"]["number_not_in_sources"] == 1
    assert s["repeated_questions"] == 1
    assert summarize([]) == {"questions": 0}


def test_warning_codes():
    assert warning_code("These numbers do not appear in the sources: 170.") == "number_not_in_sources"
    assert warning_code("Low confidence: the cited sources only weakly match") == "low_confidence"
    assert warning_code("something new") == "other"
