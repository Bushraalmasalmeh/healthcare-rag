# Deploying the healthcare assistant

How to run this system for real users (for example on a clinic computer or a small server), keep it
fast, keep patient data private, and update it safely. Everything runs on one machine with no
internet connection required after setup.

## 1. What runs where

```
 Users' browsers ──► Chat (Streamlit, :8501) ─┐
 Other apps ───────► API  (FastAPI,   :8000) ─┼─► Python pipeline ──► Ollama (:11434, Qwen2.5-3B)
                                              │     ├─ bge-m3 embeddings (GPU)
                                              │     ├─ bge-reranker-v2-m3 (GPU)
                                              │     └─ ChromaDB index (vectorstore/)
 data/raw/ (your documents) ──► update_index ─┘
 logs/ (usage log, no question text by default)
```

| Folder | Contains | Back up? |
|---|---|---|
| `data/raw/` | Your source documents | **Yes**: the only thing that can't be rebuilt |
| `data/processed/`, `vectorstore/` | Cleaned text and search index | No: `python scripts/update_index.py --force` rebuilds them |
| `logs/` | Usage logs and the key that protects question IDs | Optional |
| `.env` | Settings (and `API_KEY` if used) | Yes, kept private |

## 2. Hardware

Measured on the development laptop (RTX 4050 Laptop, 6 GB VRAM, 16 GB RAM):

| Part | GPU memory |
|---|---|
| Qwen2.5-3B (Q4_K_M) in Ollama, 8k context | ~2.4 GB |
| bge-m3 embeddings (fp16) | ~1.1 GB |
| bge-reranker-v2-m3 (fp16) | ~1.1 GB |
| CUDA overhead | ~0.5 GB |

- **Minimum:** NVIDIA GPU with 6 GB, 16 GB RAM, 15 GB free disk (SSD strongly recommended).
- **Without a GPU** it works but is slow (tens of seconds per answer). Set `USE_RERANKER=false`
  to save the most time, and re-run the evaluation to check quality.
- **Laptops should be plugged in.** On battery, Windows and the NVIDIA driver cap the GPU. Measured
  on battery: re-ranking 20 passages took ~1.1 s and embedding one short question ~140 ms, several
  times slower than this GPU normally manages. Run `python scripts/benchmark.py` plugged in to
  see your real numbers.

## 3. Speed

Measured during development with models loaded: about 3 s per question on average across the
36-question evaluation (7 s at most), and about 1 s for "I don't know" answers, which skip
generation. Measure your own machine with `python scripts/benchmark.py`.

What is already tuned:
- **Re-ranking 10 candidates** instead of 20: same retrieval quality on the evaluation set
  (even 5 kept every correct source), about a third faster. Raise `RETRIEVAL_CANDIDATE_K` if
  the document collection grows into the thousands of passages.
- **Warm-up at startup:** the chat and API run every model once before the first user, so
  nobody waits for GPU initialization.
- **Keep the LLM in memory:** `LLM_KEEP_ALIVE=30m` (default). On a dedicated server set
  `LLM_KEEP_ALIVE=-1` so Ollama never unloads it; a reload takes 10–75 s.
- **Offline model loading:** `HF_HUB_OFFLINE=1` (added by `setup.bat`) skips ~12 network calls
  per model load.

Cold start (first launch after a reboot) is dominated by reading ~5 GB of model files from disk:
1–2 minutes on an SSD, more on a hard disk. After that, everything stays in memory.

## 4. Running it as a service (Windows)

1. **Ollama:** install the Ollama app; it starts with Windows. For a server, set these
   *system* environment variables and restart Ollama:
   - `OLLAMA_KEEP_ALIVE=-1` (never unload the model)
   - `OLLAMA_NUM_PARALLEL=1` (one request at a time; matches the app's own queue)
2. **Chat and/or API:** create a Task Scheduler task:
   - Trigger: *At startup* (or *At log on* for a desktop).
   - Action: `C:\path\to\project\.venv\Scripts\python.exe` with arguments
     `-m streamlit run ui\app.py` (chat) or `scripts\serve_api.py` (API); *Start in* the project folder.
   - Settings: *Restart if the task fails*, every 1 minute, up to 3 times.
3. Check it is alive with `GET http://127.0.0.1:8000/health` (API) or by opening the chat.

On Linux, the same commands run as `systemd` services; install Ollama from ollama.com.

## 5. Network and access

- **Default: this computer only.** The chat and the API listen on `127.0.0.1`/`localhost`.
- **To serve other computers on the clinic network:**
  - Put a reverse proxy in front (IIS, Caddy or nginx) that adds **HTTPS** and **sign-in**.
    Don't expose Streamlit or the API directly: neither has user accounts.
  - For the API, also set `API_KEY` in `.env`; clients send it as the `X-API-Key` header.
  - Allow the ports only from the clinic's subnet in Windows Firewall.
- **No internet is needed at runtime.** You can block outbound traffic for this machine.

## 6. Privacy and safety

- **Documents and questions never leave the machine:** local models, `HF_HUB_OFFLINE=1`,
  Chroma telemetry off, Streamlit usage statistics off, no web fonts.
- **Usage logs** (`logs/queries-YYYY-MM-DD.jsonl`) record behavior only: language, refused,
  emergency, number of sources, best relevance, warning types, timings. Question and answer
  **text is not stored** unless `LOG_QUESTIONS=true`; questions are identified by a keyed hash.
  Files older than `LOG_RETENTION_DAYS` (90) are deleted automatically. Only enable
  `LOG_QUESTIONS` with users' informed agreement and your data-protection officer's approval.
- **Don't index documents that identify patients** (records, referral letters). The assistant is
  meant for guidelines, leaflets and policies. Anyone who can use the chat can retrieve any
  indexed text.
- **Regulation:** check which rules apply to you (for example data-protection laws such as
  Saudi Arabia's PDPL or HIPAA in the US, and whether local rules treat decision-support software
  as a medical device). This guide is not legal advice.
- **Clinical safety:** the assistant gives information, not diagnoses. Keep the disclaimer
  visible, make sure staff know emergencies are redirected to urgent care, and assign a person
  to review the usage report and the evaluation results.

## 7. Model licenses

| Model | License | Commercial use |
|---|---|---|
| `Qwen/Qwen2.5-3B-Instruct` (answers) | Qwen Research License | **No**: "research or evaluation purposes only" without separate permission from Alibaba Cloud. Fine for this course project. |
| `BAAI/bge-m3` (embeddings) | MIT | Yes |
| `BAAI/bge-reranker-v2-m3` (re-ranker) | Apache 2.0 | Yes |

Check each model card for the current terms before deployment. For commercial or production
clinic use, switch the answer model to one whose license allows it (change `ollama/Modelfile`
and `LLM_MODEL`), then **re-run the evaluation** and compare reports before going live.

## 8. Updating safely

| Change | Steps |
|---|---|
| Add or remove documents | Upload in the chat, or change `data/raw/` and run `python scripts/update_index.py` (run.bat does it at start) |
| Change chunking or embedding settings | Edit `.env`, then `python scripts/update_index.py` (detects the change and rebuilds) |
| Change the answer model or prompts | `python scripts/evaluate.py` before and after; keep the change only if the report is as good or better |
| Update Python packages | `pip install -U -r requirements.txt`, then `pytest` and `python scripts/evaluate.py` |

Evaluation exists because a change that looks fine on one question can make things worse overall:
a prompt edit during development looked like a fix in the chat but cut answered questions from
100% to 84% in the evaluation, and was reverted.

## 9. Monitoring

- `python scripts/usage_report.py --days 7` or `GET /stats?days=7` (API): number of questions,
  languages, share answered "I don't know", emergencies, warning types, median and 95th-percentile
  time.
- `GET /health`: model names, document and passage counts; `status: degraded` if the index is empty.
- What to act on:
  - Many "I don't know" answers → users ask about topics the documents don't cover; add documents.
  - Many `low_confidence` or `number_not_in_sources` warnings → review answers; improve the PDFs
    (text-based, not scanned) or use a stronger model.
  - Rising 95th-percentile time → laptop on battery, GPU memory pressure, or the model is being
    unloaded (see `OLLAMA_KEEP_ALIVE`).

## 10. Go-live checklist

- [ ] Machine plugged in, GPU drivers current, `python scripts/check_env.py` passes.
- [ ] Answer model license allows your use (section 7).
- [ ] Only intended documents in `data/raw/`; no patient-identifying files.
- [ ] `python scripts/evaluate.py` run on **your** documents, with test questions from real users
      added to `evaluation/questions.jsonl`; results reviewed by a clinician.
- [ ] Access: localhost only, or reverse proxy with HTTPS and sign-in; `API_KEY` set if the API is used.
- [ ] `OLLAMA_KEEP_ALIVE=-1`, service restarts on failure, `/health` checked.
- [ ] Backup of `data/raw/` and `.env`.
- [ ] Someone named to review `usage_report.py` weekly.
