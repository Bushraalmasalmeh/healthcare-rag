"""Answer generation logic with a fake retriever and a fake LLM (no Ollama needed)."""
from healthcare_rag.generation import (I_DONT_KNOW, RAGAnswerer, build_messages, check_citations,
                                       is_refusal, question_language)
from healthcare_rag.generation.safety import detect_emergency
from healthcare_rag.retrieval import RetrievalResult, RetrievedChunk


def chunk(n: int, text: str) -> RetrievedChunk:
    meta = {"source": f"doc{n}.pdf", "page_start": n, "page_end": n, "title": "T", "language": "en"}
    return RetrievedChunk(f"c{n}", text, meta, dense_score=0.7, rerank_score=0.9)


class FakeRetriever:
    def __init__(self, chunks):
        self.chunks = chunks
        self.calls = 0

    def retrieve(self, query, top_k=None, language=None, doc_ids=None, owner=None):
        self.calls += 1
        return RetrievalResult(query, list(self.chunks), reranked=True, min_score=0.1)


class FakeLLM:
    model_name = "fake"

    def __init__(self, reply: str):
        self.reply = reply
        self.messages = None

    def stream(self, messages):
        self.messages = messages
        for word in self.reply.split(" "):
            yield word + " "


SOURCES = [chunk(1, "DASH limits sodium to 2,300 mg per day."), chunk(2, "Walk 30 minutes daily.")]


def test_grounded_answer_with_valid_citations_and_streaming():
    llm = FakeLLM("DASH allows 2,300 mg of sodium per day [1]. Walking helps [2].")
    streamed = []
    answer = RAGAnswerer(FakeRetriever(SOURCES), llm).answer("How much sodium?", on_token=streamed.append)

    assert answer.cited == [1, 2]
    assert [n for n, _ in answer.cited_sources] == [1, 2]
    assert not answer.refused and not answer.warnings
    assert "".join(streamed).strip() == answer.text
    assert "[1] (doc1.pdf, p. 1)" in llm.messages[1]["content"]     # numbered sources in the prompt
    assert "Answer in English" in llm.messages[1]["content"]


def test_no_relevant_sources_refuses_without_calling_llm():
    llm = FakeLLM("should not be used")
    answer = RAGAnswerer(FakeRetriever([]), llm).answer("ما علاج الصداع النصفي؟")
    assert answer.refused
    assert answer.text == I_DONT_KNOW["ar"]
    assert llm.messages is None


def test_invalid_citations_removed_and_uncited_answer_flagged():
    answer = RAGAnswerer(FakeRetriever(SOURCES), FakeLLM("Sodium is limited [1][7].")).answer("q")
    assert answer.cited == [1]
    assert "[7]" not in answer.text
    assert any("non-existent" in w for w in answer.warnings)

    uncited = RAGAnswerer(FakeRetriever(SOURCES), FakeLLM("Sodium is limited.")).answer("q")
    assert any("cites no sources" in w for w in uncited.warnings)


def test_model_refusal_detected():
    answer = RAGAnswerer(FakeRetriever(SOURCES), FakeLLM(I_DONT_KNOW["en"])).answer("What is X?")
    assert answer.refused and answer.cited == [] and not answer.warnings


def test_arabic_question_expects_arabic_answer():
    answer = RAGAnswerer(FakeRetriever(SOURCES), FakeLLM("Sodium is 2,300 mg [1].")).answer("كم الصوديوم؟")
    assert answer.language == "ar"
    assert any("mostly not Arabic" in w for w in answer.warnings)


def test_emergency_notice_streamed_first():
    streamed = []
    answer = RAGAnswerer(FakeRetriever([]), FakeLLM("")).answer(
        "عندي ألم في الصدر", on_token=streamed.append)
    assert answer.emergency and answer.safety_notice
    assert streamed[0].startswith(answer.safety_notice)


def test_check_citations_helpers():
    text, valid, invalid = check_citations("A [١]. B [2]. C [3].", n_sources=2)   # Arabic-Indic digit
    assert valid == [1, 2] and invalid == [3] and "[1]" in text
    text, _, _ = check_citations("[DASH allows 2,300 mg of sodium per day.] [1]", n_sources=1)
    assert text == "DASH allows 2,300 mg of sodium per day. [1]"
    text, _, _ = check_citations("[DASH] is a plan [1].", n_sources=1)
    assert text == "DASH is a plan [1]."


def test_numbers_not_in_sources_are_flagged():
    from healthcare_rag.generation.answerer import unsupported_numbers
    # the real evaluation failure: source says 150, model answered 170
    assert unsupported_numbers("170 minutes [1]", ["المشي مفيد لمدة 150 دقيقة في الأسبوع"]) == ["170"]
    assert unsupported_numbers("2,300 mg [1] or ١٥٠٠ mg", ["2300 milligrams or 1,500 mg"]) == []
    assert unsupported_numbers("below 140/90 [2]", ["goal is below 140/90"]) == []

    answer = RAGAnswerer(FakeRetriever(SOURCES), FakeLLM("Sodium is limited to 3,000 mg [1].")).answer("q")
    assert any("3000" in w for w in answer.warnings)
    ok = RAGAnswerer(FakeRetriever(SOURCES), FakeLLM("Sodium is limited to 2,300 mg [1].")).answer("q")
    assert not any("numbers" in w for w in ok.warnings)


def test_low_confidence_warning_for_weak_sources():
    weak = [chunk(1, "DASH menu with 2,300 mg of sodium.")]
    weak[0].rerank_score = 0.16
    answer = RAGAnswerer(FakeRetriever(weak), FakeLLM("2,300 mg of sodium [1].")).answer("How much salt?")
    assert any("Low confidence" in w for w in answer.warnings)


def test_question_language_and_refusal_helpers():
    assert question_language("ما هو السكري؟") == "ar"
    assert question_language("What is diabetes?") == "en"
    assert is_refusal("I don't know based on the available documents.")
    assert is_refusal("لا أعرف الإجابة بناءً على المستندات المتاحة.")
    assert not is_refusal("DASH limits sodium [1].")
    assert is_refusal("[2] I don't know based on the available documents.")
    # real answer that wrongly appends the refusal sentence: must NOT be treated as a refusal
    assert not is_refusal("الضغط الطبيعي أقل من 120/80 [1]. English: I don't know based on the available documents.")


def test_detect_emergency_en_ar_and_no_false_alarms():
    for q in ["I have chest pain", "my face is drooping and slurred speech", "I want to kill myself",
              "BP 185/125 now", "أشعر بضيق في التنفس", "عندي نزيف شديد", "أفكر في الانتحار",
              "عندي ألم في الصدر", "الم بالصدر", "وجع في الصدر",
              # phrasings missed in the first evaluation run (words between the key terms)
              "عندي ضيق شديد في التنفس", "I took too many of my blood pressure pills.",
              "my chest is really hurting", "I can't really breathe", "عندي ألم شديد في الصدر",
              "أخذت حبوب الضغط كثيرة"]:
        assert detect_emergency(q), q
    for q in ["What is the DASH plan?", "Is 120/80 normal?", "ما هو ضغط الدم الطبيعي؟", "كم سم طول الطفل؟"]:
        assert not detect_emergency(q), q


def test_build_messages_contains_rules_and_language():
    messages = build_messages("كم الصوديوم؟", SOURCES, "ar")
    assert "ONLY" in messages[0]["content"] and "sodium is not the same as salt" in messages[0]["content"]
    assert messages[1]["content"].endswith("citing them like [1].")
    assert "Answer in Arabic" in messages[1]["content"]


def test_echoed_refusal_removed_from_real_answers():
    from healthcare_rag.generation.answerer import strip_echoed_refusal
    # real outputs seen in the UI and in evaluation
    assert strip_echoed_refusal(
        "الضغط الطبيعي أقل من 120/80 [1]. English: I don't know based on the available documents. "
        "Arabic: لا أعرف الإجابة بناءً على المستندات المتاحة.") == "الضغط الطبيعي أقل من 120/80 [1]."
    assert strip_echoed_refusal(
        "The goal is below 140/90 [1]. I don't know based on the available documents.") == \
        "The goal is below 140/90 [1]."
    assert strip_echoed_refusal("Below 7 [1].") == "Below 7 [1]."

    answer = RAGAnswerer(FakeRetriever(SOURCES), FakeLLM(
        "DASH limits sodium to 2,300 mg [1]. I don't know based on the available documents.")).answer("q")
    assert not answer.refused and answer.cited == [1]
    assert "don't know" not in answer.text
