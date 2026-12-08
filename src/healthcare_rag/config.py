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
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.1"))
LLM_NUM_CTX = int(os.getenv("LLM_NUM_CTX", "8192"))
LLM_MAX_ANSWER_TOKENS = int(os.getenv("LLM_MAX_ANSWER_TOKENS", "512"))
LLM_SEED = int(os.getenv("LLM_SEED", "42"))
# Keep the model in GPU memory between questions (first load takes over a minute)
LLM_KEEP_ALIVE = os.getenv("LLM_KEEP_ALIVE", "30m")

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

# Retrieval: dense search for RETRIEVAL_CANDIDATE_K chunks -> re-rank -> keep RETRIEVAL_TOP_K
# that score at least the minimum. Nothing above the minimum => the assistant says "I don't know".
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
USE_RERANKER = os.getenv("USE_RERANKER", "true").lower() in ("1", "true", "yes")
RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "5"))
# 10 candidates: same retrieval quality as 20 on the evaluation set (even 5 kept every correct
# source), about a third less re-ranking time. Raise it if the document collection grows a lot.
RETRIEVAL_CANDIDATE_K = int(os.getenv("RETRIEVAL_CANDIDATE_K", "10"))
RERANK_MIN_SCORE = float(os.getenv("RERANK_MIN_SCORE", "0.1"))   # re-ranker relevance, 0..1
DENSE_MIN_SCORE = float(os.getenv("DENSE_MIN_SCORE", "0.5"))     # cosine similarity, used without re-ranker
# With the re-ranker, also drop passages scoring under this share of the best passage's score.
# A passage that barely clears the fixed cut-off next to a strong one is noise: it made the 3B
# model answer "I don't know" although the strong passage held the answer. 0 turns this off.
RERANK_RELATIVE_MIN = float(os.getenv("RERANK_RELATIVE_MIN", "0.25"))
# Hybrid search: KEYWORD_K of the candidates come from keyword (BM25) search, the rest from vector
# search; the re-ranker then orders them all. Needs the re-ranker (keyword scores are not
# comparable with cosine similarity). HYBRID_SEARCH=false gives vector search only.
HYBRID_SEARCH = os.getenv("HYBRID_SEARCH", "true").lower() in ("1", "true", "yes")
KEYWORD_K = int(os.getenv("KEYWORD_K", "5"))
# API (FastAPI). Localhost only by default. Set API_KEY to require an "X-API-Key" header.
API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "8000"))
API_KEY = os.getenv("API_KEY", "")
# The web interface served by the API at "/": the built React app. Build it with "npm run build" in frontend/.
WEB_DIR = BASE_DIR / "frontend" / "dist"
# Staff accounts for the web interface (SQLite). Set ACCOUNTS=false to run without sign-in.
ACCOUNTS_ENABLED = os.getenv("ACCOUNTS", "true").lower() in ("1", "true", "yes")
ACCOUNTS_DB = Path(os.getenv("ACCOUNTS_DB", BASE_DIR / "data" / "accounts.db"))
# Files one person adds for their own questions only (never part of the shared library)
PRIVATE_DIR = BASE_DIR / "data" / "private"
FIRST_ADMIN_FILE = BASE_DIR / "data" / "first-admin-invite.txt"

# Usage logging (logs/queries-YYYY-MM-DD.jsonl). Privacy by default: question and answer TEXT are
# never written unless LOG_QUESTIONS=true; questions are identified only by a keyed hash.
LOG_DIR = BASE_DIR / "logs"
LOG_QUERIES = os.getenv("LOG_QUERIES", "true").lower() in ("1", "true", "yes")
LOG_QUESTIONS = os.getenv("LOG_QUESTIONS", "false").lower() in ("1", "true", "yes")
LOG_RETENTION_DAYS = int(os.getenv("LOG_RETENTION_DAYS", "90"))

# Evaluation: a larger local model judges whether answers are supported by their sources
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "qwen2.5:7b")

# Answers whose best cited source scores below this get a "low confidence, verify" warning
LOW_CONFIDENCE_SCORE = float(os.getenv("LOW_CONFIDENCE_SCORE", "0.3"))

# Vector store
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "healthcare_docs")

for _dir in (DATA_RAW_DIR, DATA_PROCESSED_DIR, VECTORSTORE_DIR):
    _dir.mkdir(parents=True, exist_ok=True)
