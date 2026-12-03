"""Search the vector index from the command line (debug tool; no LLM involved).

Usage (from the project root, venv activated):
    python scripts/search.py "What is the DASH eating plan?"
    python scripts/search.py "ما هو ضغط الدم الطبيعي؟" -k 3
    python scripts/search.py "normal blood pressure" --language ar   # only Arabic chunks
"""
import argparse
import logging
import sys

from healthcare_rag.indexing import SentenceTransformerEmbedder, VectorStore


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query")
    parser.add_argument("-k", type=int, default=5, help="number of results (default 5)")
    parser.add_argument("--language", choices=["ar", "en", "mixed"], help="only return chunks in this language")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING)

    where = {"language": args.language} if args.language else None
    hits = VectorStore().search(args.query, SentenceTransformerEmbedder(), k=args.k, where=where)

    print(f'\nQuery: {args.query}\n')
    for rank, hit in enumerate(hits, start=1):
        preview = " ".join(hit.text.split())[:220]
        print(f"{rank}. score={hit.score:.3f} | {hit.citation} | {hit.metadata['language']}")
        print(f"   {preview}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
