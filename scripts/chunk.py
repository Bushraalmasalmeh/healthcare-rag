"""Chunk the ingested documents in data/processed into data/processed/chunks.jsonl.

Usage (from the project root, venv activated):
    python scripts/chunk.py
    python scripts/chunk.py --show 3        # also print 3 sample chunks per language
"""
import argparse
import statistics
import sys
from collections import defaultdict

from healthcare_rag import config
from healthcare_rag.chunking import chunk_documents, default_chunker, save_chunks
from healthcare_rag.ingestion import load_processed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--show", type=int, default=0, help="print N sample chunks per language")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    documents = load_processed(config.DATA_PROCESSED_DIR)
    if not documents:
        print("No ingested documents found. Run: python scripts/ingest.py")
        return 1

    chunks = chunk_documents(documents, default_chunker())
    save_chunks(chunks, config.CHUNKS_PATH)

    print(f"{len(chunks)} chunks from {len(documents)} documents -> {config.CHUNKS_PATH}")
    print(f"settings: max={config.CHUNK_MAX_TOKENS} overlap={config.CHUNK_OVERLAP_TOKENS} "
          f"min={config.CHUNK_MIN_TOKENS} tokens\n")

    per_doc = defaultdict(int)
    by_lang = defaultdict(list)
    for c in chunks:
        per_doc[c.source] += 1
        by_lang[c.language].append(c.token_count)
    for source, n in per_doc.items():
        print(f"  {source[:50]:50} {n:>3} chunks")
    print()
    for lang, sizes in sorted(by_lang.items()):
        print(f"  {lang:6} {len(sizes):>3} chunks  tokens min={min(sizes)} "
              f"median={statistics.median(sizes):.0f} max={max(sizes)}")

    if args.show:
        shown = defaultdict(int)
        for c in chunks:
            if shown[c.language] < args.show:
                shown[c.language] += 1
                print(f"\n--- {c.chunk_id} | {c.source} p.{c.page_label} | {c.language} | {c.token_count} tokens")
                print(c.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
