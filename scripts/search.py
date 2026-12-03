"""Search the knowledge base from the command line (retrieval only, no LLM).

Usage (from the project root, venv activated):
    python scripts/search.py "What is the DASH eating plan?"
    python scripts/search.py "ما هو ضغط الدم الطبيعي؟" -k 3
    python scripts/search.py "normal blood pressure" --language ar   # only Arabic chunks
    python scripts/search.py "insulin" --no-rerank                   # vector search only
    python scripts/search.py "broken arm" --show-rejected            # see what the cut-off removed
"""
import argparse
import logging
import sys
import time

from healthcare_rag.retrieval import build_retriever


def print_chunk(rank: int, chunk) -> None:
    rerank = f" rerank={chunk.rerank_score:.3f}" if chunk.rerank_score is not None else ""
    print(f"{rank}. dense={chunk.dense_score:.3f}{rerank} | {chunk.citation} | {chunk.metadata['language']}")
    print(f"   {' '.join(chunk.text.split())[:220]}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query")
    parser.add_argument("-k", type=int, default=None, help="number of results (default from config)")
    parser.add_argument("--language", choices=["ar", "en"], help="only return chunks in this language")
    parser.add_argument("--no-rerank", action="store_true", help="skip the re-ranker")
    parser.add_argument("--show-rejected", action="store_true", help="also list candidates below the cut-off")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.ERROR)

    retriever = build_retriever(use_reranker=not args.no_rerank)
    start = time.perf_counter()
    result = retriever.retrieve(args.query, top_k=args.k, language=args.language)
    elapsed = time.perf_counter() - start

    mode = "re-ranked" if result.reranked else "vector search only"
    print(f"\nQuery: {result.query}\n({mode}, cut-off {result.min_score}, {elapsed:.2f}s)\n")
    if not result.found:
        best = f"{result.best_score:.3f}" if result.best_score is not None else "n/a"
        print(f"No relevant passages found (best score {best} < {result.min_score}).")
        print('The assistant would answer: "I don\'t know based on the available documents."\n')
    for rank, chunk in enumerate(result.chunks, start=1):
        print_chunk(rank, chunk)
    if args.show_rejected and result.rejected:
        print("--- below cut-off ---")
        for rank, chunk in enumerate(result.rejected[:5], start=1):
            print_chunk(rank, chunk)
    return 0


if __name__ == "__main__":
    sys.exit(main())
