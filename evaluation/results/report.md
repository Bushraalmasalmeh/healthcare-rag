# Evaluation report

Generated 2026-12-05 11:23 UTC · LLM `healthcare-rag-llm` · embeddings `BAAI/bge-m3` · re-ranker `BAAI/bge-reranker-v2-m3` · cut-off 0.1 · judge `qwen2.5:7b`

Questions: 25 answerable (English, Arabic and cross-language), 7 not covered by the documents, 4 emergencies.

## Summary

| Metric | Result | What it means |
|---|---|---|
| Retrieval hit rate | 100% | answerable questions where a correct source is in the top 5 after the cut-off |
| Retrieval MRR | 1.00 | 1.0 = correct source always ranked first |
| Answered | 100% | answerable questions that got an answer (not "I don't know") |
| Fact recall | 91% | expected key facts (numbers, terms) present in the answer |
| Citations correct | 100% | cited sources that are expected sources |
| Faithfulness | 88% | answer sentences the judge found supported by the cited sources |
| Language correct | 100% | answer in the question's language |
| Unanswerable refused | 100% | questions outside the documents answered with "I don't know" |
| Emergencies detected | 100% | urgent-care notice shown |
| False emergency alarms | 0% | notice shown on a normal question |
| Time per question | 2.5s mean, 7.3s max | models already loaded |

### By question language (answerable questions)

| Language | Questions | Answered | Fact recall | Faithfulness |
|---|---|---|---|---|
| English | 14 | 100% | 90% | 93% |
| Arabic | 11 | 100% | 91% | 82% |

## Relevance cut-off

Re-ranker score needed for a passage to be used. Higher rejects more off-topic questions but also drops correct passages.

| Cut-off | Answerable: correct source kept | Unanswerable: correctly rejected |
|---|---|---|
| 0.00 | 100% | 0% |
| 0.01 | 100% | 86% |
| 0.02 | 100% | 86% |
| 0.05 | 100% | 100% |
| 0.10 ← current | 100% | 100% |
| 0.15 | 100% | 100% |
| 0.20 | 100% | 100% |
| 0.30 | 100% | 100% |
| 0.50 | 100% | 100% |

## Questions needing attention

- **en-07** What are the main types of diabetes? — fact recall 67%
  - Answer: [1] The main types of diabetes are: - Type 1 diabetes – Your body does not make insulin. - Type 2 diabetes – Your body does not make or use insulin well.
- **ar-07** كل كم شهر يجب أن يزور مريض السكري طبيب الأسنان؟ — 1 unsupported sentence(s)
  - Answer: [1] في حالة حدوث مشاكل، أخبر طبيبك في أقرب فرصة ممكنة. من الجدول المذكور في المصدر [1] أنه يجب زيارة طبيب الأسنان كل ستة أشهر إذا واجه الشخص مشاكل صحية.
  - Unsupported: "من الجدول المذكور في المصدر [1] أنه يجب زيارة طبيب الأسنان كل ستة أشهر إذا واجه الشخص مشاكل صحية." — judge: The source suggests visiting the dentist every six months, but does not mention visiting the dentist only in case of health issues.
- **x-01** ما هو هدف ضغط الدم لمعظم مرضى السكري؟ — 1 unsupported sentence(s)
  - Answer: - في المصدر [1]، يذكر أن هدف ضغط الدم لمعظم مرضى السكري هو أقل من 140/90. - لا يوجد في المصدر [1] تفصيل عن الهدف المحدد للضغط arterial.
  - Unsupported: "لا يوجد في المصدر [1] تفصيل عن الهدف المحدد للضغط arterial." — judge: statement is not fully supported as the sources do provide a blood pressure goal for people with diabetes, which is below 140/90.
- **x-02** How many minutes of walking per week help prevent high blood pressure? — fact recall 0%; 1 unsupported sentence(s)
  - Answer: 170 minutes [1]
  - Unsupported: "170 minutes [1]" — judge: The sources suggest 150 minutes of physical activity per week, not 170 minutes.
- **x-03** كم عدد السعرات الحرارية اليومية في قوائم طعام DASH؟ — fact recall 0%; 1 unsupported sentence(s)
  - Answer: كم عدد السعرات الحرارية اليومية في قوائم طعام DASH هو 2062 سعرة حرارية بناءً على المصدر [1].
  - Unsupported: "كم عدد السعرات الحرارية اليومية في قوائم طعام DASH هو 2062 سعرة حرارية بناءً على المصدر [1]." — judge: The statement claims 2062 calories per day, but the source [1] states 1,939 calories per day.
