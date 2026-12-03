# Healthcare RAG

Local question answering over healthcare documents. Everything runs on this machine:
Hugging Face models, LLM served by Ollama, ChromaDB vector store.

> Informational tool only — not a substitute for professional medical judgement.

## Stack
| Part | Choice |
|---|---|
| LLM | `Qwen2.5-3B-Instruct` Q4_K_M GGUF (Hugging Face) → Ollama model `healthcare-rag-llm` |
| Embeddings | `BAAI/bge-base-en-v1.5` (switch to `BAAI/bge-m3` for Arabic) via sentence-transformers |
| Vector store | ChromaDB (persistent, on disk) |
| API / UI | FastAPI + Streamlit |

## Project structure
```
AI Model/
├── README.md
├── pyproject.toml            # package + dependencies
├── requirements.txt          # installs the package (-e .[dev])
├── .env.example              # copy to .env to override settings
├── setup.bat / setup.ps1     # one-click setup (Windows)
├── ollama/
│   └── Modelfile             # custom Ollama model (temperature, context size)
├── src/healthcare_rag/       # the application package
│   ├── config.py             # paths, model names, settings
│   ├── ingestion/            # Step 3  load & clean documents
│   ├── chunking/             # Step 4  split into chunks
│   ├── indexing/             # Step 5  embeddings + ChromaDB
│   ├── retrieval/            # Step 6  retriever / re-ranker
│   ├── generation/           # Step 7  prompt + Ollama answer
│   └── api/                  # Step 9  FastAPI app
├── ui/                       # Step 9  Streamlit chat interface
├── evaluation/               # Step 8  test questions + metrics
├── scripts/
│   └── check_env.py          # environment smoke test
├── tests/                    # pytest unit tests
├── data/
│   ├── raw/                  # put source PDFs / DOCX here
│   └── processed/            # cleaned text output
└── vectorstore/              # ChromaDB files (generated)
```

## Quick start (Windows)
Prerequisites: [Python 3.10+](https://www.python.org/downloads/) and [Ollama](https://ollama.com/download).

**Double-click `setup.bat`** — it creates the virtual environment, installs everything
(CUDA PyTorch if an NVIDIA GPU is present), pulls the model from Hugging Face into Ollama,
and runs the environment check.

## Manual setup (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install torch --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt

ollama pull hf.co/Qwen/Qwen2.5-3B-Instruct-GGUF:Q4_K_M
ollama create healthcare-rag-llm -f ollama/Modelfile

python scripts/check_env.py
pytest
```
