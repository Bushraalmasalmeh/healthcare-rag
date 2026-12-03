"""Rebuild the knowledge base only if documents in data/raw (or index settings) changed.

Usage (from the project root, venv activated):
    python scripts/update_index.py           # rebuild if needed
    python scripts/update_index.py --force   # always rebuild

Replaces running ingest.py, chunk.py and build_index.py by hand. run.bat calls this on every start.
"""
import argparse
import logging
import sys

from healthcare_rag import config
from healthcare_rag.ingestion.pipeline import find_source_files
from healthcare_rag.knowledge_base import index_is_current


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="rebuild even if nothing changed")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    logging.getLogger("pypdf").setLevel(logging.ERROR)

    files = find_source_files(config.DATA_RAW_DIR)
    if not files:
        print(f"No documents found. Put PDF, DOCX, TXT or MD files in {config.DATA_RAW_DIR}")
        return 1
    if not args.force and index_is_current():
        print(f"Knowledge base is up to date ({len(files)} documents).")
        return 0

    print(f"Documents changed: rebuilding the knowledge base from {len(files)} files...")
    from healthcare_rag.indexing import SentenceTransformerEmbedder   # loaded only when needed
    from healthcare_rag.knowledge_base import rebuild_knowledge_base

    summary = rebuild_knowledge_base(SentenceTransformerEmbedder())
    print(f"Indexed {summary.documents} documents as {summary.chunks} chunks in {summary.seconds:.0f}s.")
    for source, warnings in summary.warnings.items():
        for warning in warnings:
            print(f"  ! {source}: {warning}")
    return 0 if summary.chunks else 1


if __name__ == "__main__":
    sys.exit(main())
