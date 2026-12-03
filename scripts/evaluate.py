"""Evaluate the assistant on evaluation/questions.jsonl and write a report.

Usage (from the project root, venv activated, Ollama running):
    python scripts/evaluate.py                 # retrieval + answers + faithfulness judge
    python scripts/evaluate.py --skip-judge    # faster, no judge model needed

Outputs evaluation/results/report.md and evaluation/results/results.json.
The faithfulness judge uses JUDGE_MODEL (default qwen2.5:7b) in Ollama: ollama pull qwen2.5:7b
"""
import argparse
import gc
import json
import logging
import sys
from pathlib import Path

from healthcare_rag import config
from healthcare_rag.evaluation.judge import OllamaJudge
from healthcare_rag.evaluation.metrics import load_questions
from healthcare_rag.evaluation.runner import (THRESHOLDS, build_report, evaluate_answers, evaluate_faithfulness,
                                              evaluate_retrieval, strip_private, summarize, threshold_sweep, timed)
from healthcare_rag.generation import build_answerer

ROOT = config.BASE_DIR / "evaluation"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--questions", type=Path, default=ROOT / "questions.jsonl")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results")
    parser.add_argument("--skip-judge", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.ERROR)

    questions = load_questions(args.questions)
    print(f"{len(questions)} questions from {args.questions}")

    print("Loading models...")
    answerer = build_answerer()
    answerer.llm.warm_up()

    retrieval, secs = timed(evaluate_retrieval, questions, answerer.retriever)
    print(f"[1/3] retrieval evaluated in {secs:.0f}s")
    answers, secs = timed(evaluate_answers, questions, answerer)
    print(f"[2/3] answers generated in {secs:.0f}s")

    judged = False
    if not args.skip_judge:
        # free GPU memory for the bigger judge model: drop torch models and unload the 3B LLM
        answerer.llm.client.chat(model=answerer.llm.model_name, messages=[], keep_alive=0)
        del answerer
        gc.collect()
        try:
            import torch
            torch.cuda.empty_cache()
        except ImportError:
            pass
        judge = OllamaJudge()
        if judge.available():
            _, secs = timed(evaluate_faithfulness, answers, judge)
            judge.unload()
            judged = True
            print(f"[3/3] faithfulness judged by {judge.model_name} in {secs:.0f}s")
        else:
            print(f"[3/3] skipped: judge model '{judge.model_name}' not found in Ollama "
                  f"(ollama pull {judge.model_name})")
    else:
        print("[3/3] faithfulness judge skipped")

    summary = summarize(retrieval, answers)
    sweep = threshold_sweep(retrieval, THRESHOLDS, config.RETRIEVAL_TOP_K)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "report.md").write_text(build_report(summary, sweep, answers, judged), encoding="utf-8")
    (args.output_dir / "results.json").write_text(json.dumps(
        {"summary": summary, "threshold_sweep": sweep, "retrieval": retrieval, "answers": strip_private(answers)},
        ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nReport: {args.output_dir / 'report.md'}")
    for key in ("retrieval_hit_at_cutoff", "answered", "fact_recall", "faithfulness", "unanswerable_refused",
                "emergency_detected", "false_emergency"):
        print(f"  {key:26} {summary[key]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
