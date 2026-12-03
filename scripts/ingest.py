"""Ingest documents from data/raw into cleaned JSON in data/processed.

Usage (from the project root):
    python scripts/ingest.py
    python scripts/ingest.py --input path/to/docs --output path/to/out
"""
import argparse
import logging
import sys
from pathlib import Path

from healthcare_rag import config
from healthcare_rag.ingestion import ingest_directory


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=config.DATA_RAW_DIR)
    parser.add_argument("--output", type=Path, default=config.DATA_PROCESSED_DIR)
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # pypdf is noisy about harmless font issues

    documents = ingest_directory(args.input, args.output)
    if not documents:
        print(f"No documents ingested. Put PDF/DOCX/TXT/MD files in {args.input}")
        return 1

    print(f"\nIngested {len(documents)} documents -> {args.output}\n")
    print(f"{'source':45} {'lang':6} {'pages':>5} {'chars':>7}")
    print("-" * 66)
    for doc in documents:
        print(f"{doc.source[:45]:45} {doc.language:6} {len(doc.pages):>5} {doc.char_count:>7}")
        for warning in doc.warnings:
            print(f"    ! {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
