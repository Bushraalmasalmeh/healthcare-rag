"""Central configuration for the healthcare RAG system.

Values come from environment variables (or a .env file) with safe local defaults.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# src/healthcare_rag/config.py -> project root is 3 levels up
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

# Paths
DATA_RAW_DIR = BASE_DIR / "data" / "raw"
DATA_PROCESSED_DIR = BASE_DIR / "data" / "processed"
VECTORSTORE_DIR = BASE_DIR / "vectorstore"

# Ollama (generation)
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "healthcare-rag-llm")

# Embeddings (Hugging Face, run locally via sentence-transformers)
# bge-m3: multilingual (Arabic + English), cross-lingual retrieval, 1024-dim, MIT license
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "16"))
# Chunks are <= ~350 tokens incl. title; 512 keeps GPU memory low (bge-m3 supports up to 8192)
EMBEDDING_MAX_SEQ_LENGTH = int(os.getenv("EMBEDDING_MAX_SEQ_LENGTH", "512"))

# Chunking (sizes in bge-m3 tokens; Arabic averages ~3.3 chars/token, English ~4.0)
CHUNK_MAX_TOKENS = int(os.getenv("CHUNK_MAX_TOKENS", "300"))
CHUNK_OVERLAP_TOKENS = int(os.getenv("CHUNK_OVERLAP_TOKENS", "50"))
CHUNK_MIN_TOKENS = int(os.getenv("CHUNK_MIN_TOKENS", "60"))
CHUNKS_PATH = DATA_PROCESSED_DIR / "chunks.jsonl"

# Vector store
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "healthcare_docs")

for _dir in (DATA_RAW_DIR, DATA_PROCESSED_DIR, VECTORSTORE_DIR):
    _dir.mkdir(parents=True, exist_ok=True)
