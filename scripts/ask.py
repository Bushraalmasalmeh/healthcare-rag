"""Ask the healthcare assistant a question from the command line (full RAG: retrieval + LLM).

Usage (from the project root, venv activated, Ollama running):
    python scripts/ask.py "What is the DASH eating plan?"
    python scripts/ask.py "ما هو ضغط الدم الطبيعي؟"
    python scripts/ask.py                       # interactive: ask several questions, empty line to quit
"""
import argparse
import logging
import sys

from healthcare_rag.generation import Answer, build_answerer


def print_answer_footer(answer: Answer) -> None:
    print("\n")
    if answer.cited_sources:
        print("Sources:")
        for number, chunk in answer.cited_sources:
            print(f"  [{number}] {chunk.citation}  (relevance {chunk.score:.2f})")
    for warning in answer.warnings:
        print(f"  ! {warning}")
    t = answer.timings
    gen = f", generation {t['generation_s']:.1f}s" if "generation_s" in t else ""
    print(f"  (retrieval {t['retrieval_s']:.1f}s{gen}, total {t['total_s']:.1f}s)")
    print(f"\n{answer.disclaimer}\n")


def ask(answerer, question: str, language: str | None) -> None:
    print(f"\nQ: {question}\n")
    answer = answerer.answer(question, language_filter=language,
                             on_token=lambda piece: print(piece, end="", flush=True))
    print_answer_footer(answer)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="?")
    parser.add_argument("--language", choices=["ar", "en"], help="only use sources in this language")
    parser.add_argument("--no-rerank", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.ERROR)

    print("Loading models...", flush=True)
    answerer = build_answerer(use_reranker=not args.no_rerank)
    answerer.llm.warm_up()

    if args.question:
        ask(answerer, args.question, args.language)
        return 0
    while True:
        try:
            question = input("\nQuestion (empty to quit): ").strip()
        except EOFError:
            break
        if not question:
            break
        ask(answerer, question, args.language)
    return 0


if __name__ == "__main__":
    sys.exit(main())
