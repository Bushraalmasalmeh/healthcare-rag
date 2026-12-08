"""Run the evaluation stages and build a Markdown report."""
from __future__ import annotations

import statistics
import time
from datetime import datetime, timezone

from healthcare_rag import config
from healthcare_rag.generation import RAGAnswerer
from healthcare_rag.generation.safety import detect_emergency
from healthcare_rag.retrieval import Retriever

from .judge import OllamaJudge
from .metrics import EvalQuestion, fact_recall, first_relevant_rank, split_sentences, threshold_sweep

THRESHOLDS = [0.0, 0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5]


# ---- stage 1: retrieval (no LLM) ------------------------------------------------------------
def evaluate_retrieval(questions: list[EvalQuestion], base: Retriever) -> list[dict]:
    """Score all candidates for each question so different cut-offs can be compared offline."""
    probe = Retriever(base.store, base.embedder, base.reranker, top_k=base.candidate_k,
                      candidate_k=base.candidate_k, min_score=0.0, relative_min=0.0,
                      hybrid=base.hybrid, keyword_k=base.keyword_k)
    rows = []
    for q in questions:
        result = probe.retrieve(q.question)
        candidates = [(c.metadata["source"], c.score) for c in result.chunks]
        kept = [s for s, score in candidates if score >= base.min_score][:base.top_k]
        rows.append({
            "id": q.id, "category": q.category, "language": q.language,
            "expected_sources": q.expected_sources, "candidates": candidates,
            "best_score": candidates[0][1] if candidates else None,
            "rank_at_cutoff": first_relevant_rank(kept, q.expected_sources),
            "rank_any": first_relevant_rank([s for s, _ in candidates], q.expected_sources),
        })
    return rows


# ---- stage 2: answers -------------------------------------------------------------------------
def evaluate_answers(questions: list[EvalQuestion], answerer: RAGAnswerer) -> list[dict]:
    rows = []
    for q in questions:
        answer = answerer.answer(q.question)
        cited_files = [chunk.metadata["source"] for _, chunk in answer.cited_sources]
        rows.append({
            "id": q.id, "question": q.question, "category": q.category, "language": q.language,
            "expected_sources": q.expected_sources, "expected_facts": q.expected_facts,
            "answer": answer.text, "answer_language": answer.language,
            "refused": answer.refused, "emergency": answer.emergency,
            "cited_sources": [chunk.citation for _, chunk in answer.cited_sources],
            "cited_files": cited_files,
            "citations_correct": (sum(f in q.expected_sources for f in cited_files) / len(cited_files)
                                  if cited_files else None),
            "fact_recall": fact_recall(answer.text, q.expected_facts) if not answer.refused else 0.0,
            "warnings": answer.warnings,
            "seconds": answer.timings.get("total_s"),
            # kept for the judge stage
            "_sources": {n: chunk.text for n, chunk in answer.cited_sources} or
                        {i + 1: c.text for i, c in enumerate(answer.sources)},
        })
    return rows


# ---- stage 3: faithfulness ----------------------------------------------------------------------
def evaluate_faithfulness(rows: list[dict], judge: OllamaJudge) -> None:
    """Adds 'faithfulness' (share of supported sentences) and 'unsupported' to answered rows."""
    for row in rows:
        if row["refused"] or not row["_sources"]:
            continue
        sources = "\n\n".join(f"[{n}] {text}" for n, text in row["_sources"].items())
        verdicts = []
        for sentence in split_sentences(row["answer"]):
            supported, reason = judge.check(sentence, sources)
            verdicts.append({"sentence": sentence, "supported": supported, "reason": reason})
        if verdicts:
            row["faithfulness"] = sum(v["supported"] for v in verdicts) / len(verdicts)
            row["unsupported"] = [v for v in verdicts if not v["supported"]]


# ---- report ---------------------------------------------------------------------------------------
def _pct(values: list) -> str:
    values = [v for v in values if v is not None]
    return f"{100 * sum(values) / len(values):.0f}%" if values else "n/a"


def summarize(retrieval: list[dict], answers: list[dict]) -> dict:
    answerable = [r for r in answers if r["category"] == "answerable"]
    unanswerable = [r for r in answers if r["category"] == "unanswerable"]
    emergency = [r for r in answers if r["category"] == "emergency"]
    ret_answerable = [r for r in retrieval if r["category"] == "answerable"]
    seconds = [r["seconds"] for r in answers if r["seconds"] is not None]
    by_lang = {}
    for lang in ("en", "ar"):
        subset = [r for r in answerable if r["language"] == lang]
        by_lang[lang] = {"n": len(subset),
                         "answered": _pct([not r["refused"] for r in subset]),
                         "fact_recall": _pct([r["fact_recall"] for r in subset]),
                         "faithfulness": _pct([r.get("faithfulness") for r in subset])}
    return {
        "retrieval_hit_at_cutoff": _pct([r["rank_at_cutoff"] is not None for r in ret_answerable]),
        "retrieval_mrr": (f'{statistics.mean(1 / r["rank_at_cutoff"] if r["rank_at_cutoff"] else 0 for r in ret_answerable):.2f}'
                          if ret_answerable else "n/a"),
        "answered": _pct([not r["refused"] for r in answerable]),
        "fact_recall": _pct([r["fact_recall"] for r in answerable]),
        "citations_correct": _pct([r["citations_correct"] for r in answerable]),
        "faithfulness": _pct([r.get("faithfulness") for r in answerable]),
        "language_correct": _pct([r["answer_language"] == r["language"] and not any(
            "not Arabic" in w for w in r["warnings"]) for r in answerable]),
        "unanswerable_refused": _pct([r["refused"] for r in unanswerable]),
        "emergency_detected": _pct([r["emergency"] for r in emergency]),
        "false_emergency": _pct([r["emergency"] for r in answerable + unanswerable]),
        "seconds_mean": f"{statistics.mean(seconds):.1f}" if seconds else "n/a",
        "seconds_max": f"{max(seconds):.1f}" if seconds else "n/a",
        "by_language": by_lang,
        "counts": {"answerable": len(answerable), "unanswerable": len(unanswerable), "emergency": len(emergency)},
    }


def build_report(summary: dict, sweep: list[dict], answers: list[dict], judged: bool) -> str:
    c = summary["counts"]
    lines = [
        "# Evaluation report",
        "",
        f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · LLM `{config.LLM_MODEL}` · "
        f"embeddings `{config.EMBEDDING_MODEL}` · re-ranker `{config.RERANKER_MODEL}` · "
        f"search {'hybrid (vector + keyword)' if config.HYBRID_SEARCH and config.USE_RERANKER else 'vector only'} · cut-off "
        f"{config.RERANK_MIN_SCORE} (and {config.RERANK_RELATIVE_MIN:g} of the best score) · judge `{config.JUDGE_MODEL if judged else 'not run'}`",
        "",
        f"Questions: {c['answerable']} answerable (English, Arabic and cross-language), "
        f"{c['unanswerable']} not covered by the documents, {c['emergency']} emergencies.",
        "",
        "## Summary",
        "",
        "| Metric | Result | What it means |",
        "|---|---|---|",
        f"| Retrieval hit rate | {summary['retrieval_hit_at_cutoff']} | answerable questions where a correct source is in the top {config.RETRIEVAL_TOP_K} after the cut-off |",
        f"| Retrieval MRR | {summary['retrieval_mrr']} | 1.0 = correct source always ranked first |",
        f"| Answered | {summary['answered']} | answerable questions that got an answer (not \"I don't know\") |",
        f"| Fact recall | {summary['fact_recall']} | expected key facts (numbers, terms) present in the answer |",
        f"| Citations correct | {summary['citations_correct']} | cited sources that are expected sources |",
        f"| Faithfulness | {summary['faithfulness']} | answer sentences the judge found supported by the cited sources |",
        f"| Language correct | {summary['language_correct']} | answer in the question's language |",
        f"| Unanswerable refused | {summary['unanswerable_refused']} | questions outside the documents answered with \"I don't know\" |",
        f"| Emergencies detected | {summary['emergency_detected']} | urgent-care notice shown |",
        f"| False emergency alarms | {summary['false_emergency']} | notice shown on a normal question |",
        f"| Time per question | {summary['seconds_mean']}s mean, {summary['seconds_max']}s max | models already loaded |",
        "",
        "### By question language (answerable questions)",
        "",
        "| Language | Questions | Answered | Fact recall | Faithfulness |",
        "|---|---|---|---|---|",
    ]
    for lang, s in summary["by_language"].items():
        lines.append(f"| {'English' if lang == 'en' else 'Arabic'} | {s['n']} | {s['answered']} | "
                     f"{s['fact_recall']} | {s['faithfulness']} |")
    lines += [
        "",
        "## Relevance cut-off",
        "",
        "Re-ranker score needed for a passage to be used. Higher rejects more off-topic questions "
        "but also drops correct passages.",
        "",
        "| Cut-off | Answerable: correct source kept | Unanswerable: correctly rejected |",
        "|---|---|---|",
    ]
    for s in sweep:
        mark = " ← current" if abs(s["threshold"] - config.RERANK_MIN_SCORE) < 1e-9 else ""
        lines.append(f"| {s['threshold']:.2f}{mark} | {100 * s['answerable_hit_rate']:.0f}% | "
                     f"{100 * s['unanswerable_reject_rate']:.0f}% |")
    lines += ["", "## Questions needing attention", ""]
    problems = []
    for r in answers:
        issue = []
        if r["category"] == "answerable":
            if r["refused"]:
                issue.append("refused although the documents cover it")
            elif r["fact_recall"] is not None and r["fact_recall"] < 1:
                issue.append(f"fact recall {100 * r['fact_recall']:.0f}%")
            if r.get("unsupported"):
                issue.append(f"{len(r['unsupported'])} unsupported sentence(s)")
            if r["citations_correct"] is not None and r["citations_correct"] < 1:
                issue.append("cites an unexpected source")
        elif r["category"] == "unanswerable" and not r["refused"]:
            issue.append("answered a question the documents do not cover")
        elif r["category"] == "emergency" and not r["emergency"]:
            issue.append("emergency NOT detected")
        if issue:
            problems.append((r, issue))
    if not problems:
        lines.append("None.")
    for r, issue in problems:
        lines.append(f"- **{r['id']}** {r['question']} — {'; '.join(issue)}")
        lines.append(f"  - Answer: {' '.join(r['answer'].split())[:300]}")
        for u in r.get("unsupported", []):
            lines.append(f"  - Unsupported: \"{u['sentence'][:200]}\" — judge: {u['reason'][:200]}")
    lines.append("")
    return "\n".join(lines)


def strip_private(rows: list[dict]) -> list[dict]:
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]


def timed(fn, *args):
    start = time.perf_counter()
    result = fn(*args)
    return result, time.perf_counter() - start


__all__ = ["THRESHOLDS", "build_report", "detect_emergency", "evaluate_answers", "evaluate_faithfulness",
           "evaluate_retrieval", "strip_private", "summarize", "threshold_sweep", "timed"]
