"""Step 2 smoke test: verifies every component of the RAG stack works on this machine.

Run from the project root:  python scripts/check_env.py
"""
import sys
import tempfile
import time

from healthcare_rag import config

results: list[tuple[str, bool, str]] = []


def check(name):
    def wrapper(fn):
        try:
            detail = fn()
            results.append((name, True, detail))
        except Exception as exc:  # report every failure, keep going
            results.append((name, False, f"{type(exc).__name__}: {exc}"))
        return fn
    return wrapper


@check("Python >= 3.10")
def _python():
    assert sys.version_info >= (3, 10), sys.version
    return sys.version.split()[0]


@check("PyTorch + CUDA")
def _torch():
    import torch
    if torch.cuda.is_available():
        gpu = torch.cuda.get_device_name(0)
        vram = torch.cuda.get_device_properties(0).total_memory / 1024**3
        return f"torch {torch.__version__}, GPU: {gpu} ({vram:.1f} GB)"
    return f"torch {torch.__version__}, CUDA NOT available -> embeddings will run on CPU"


@check("Ollama server + model")
def _ollama_model():
    import ollama
    client = ollama.Client(host=config.OLLAMA_HOST)
    names = [m.model for m in client.list().models]
    wanted = config.LLM_MODEL
    if not any(n == wanted or n.startswith(wanted + ":") for n in names):
        raise RuntimeError(f"model '{wanted}' not found. Available: {names}")
    return f"{config.OLLAMA_HOST} has '{wanted}'"


@check("LLM generation")
def _ollama_generate():
    import ollama
    client = ollama.Client(host=config.OLLAMA_HOST)
    start = time.perf_counter()
    resp = client.chat(
        model=config.LLM_MODEL,
        messages=[{"role": "user", "content": "In one short sentence: what is hypertension?"}],
    )
    elapsed = time.perf_counter() - start
    text = resp.message.content.strip().replace("\n", " ")
    return f"{elapsed:.1f}s -> {text[:120]}"


@check("Embedding model (Hugging Face)")
def _embeddings():
    import torch
    from sentence_transformers import SentenceTransformer, util
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer(
        config.EMBEDDING_MODEL, device=device,
        model_kwargs={"torch_dtype": torch.float16} if device == "cuda" else {},
    )
    vecs = model.encode(
        [
            "High blood pressure treatment",   # EN query
            "Managing hypertension",           # EN related
            "Knee replacement surgery",        # EN unrelated
            "علاج ارتفاع ضغط الدم",            # AR: "treatment of high blood pressure"
        ],
        normalize_embeddings=True,
    )
    related = float(util.cos_sim(vecs[0], vecs[1]))
    unrelated = float(util.cos_sim(vecs[0], vecs[2]))
    cross = float(util.cos_sim(vecs[3], vecs[1]))
    cross_unrelated = float(util.cos_sim(vecs[3], vecs[2]))
    assert related > unrelated, "English similarity looks wrong"
    assert cross > cross_unrelated, "Arabic->English similarity looks wrong (model not multilingual?)"
    return (f"{config.EMBEDDING_MODEL} on {device}, dim={vecs.shape[1]}, "
            f"EN related {related:.2f} > unrelated {unrelated:.2f}; "
            f"AR->EN related {cross:.2f} > unrelated {cross_unrelated:.2f}")


@check("Re-ranker (Hugging Face)")
def _reranker():
    if not config.USE_RERANKER:
        return "disabled (USE_RERANKER=false)"
    from healthcare_rag.retrieval import CrossEncoderReranker
    reranker = CrossEncoderReranker(config.RERANKER_MODEL)
    relevant, unrelated = reranker.score("ما هو داء السكري؟", [
        "Diabetes is a disease in which blood sugar levels are too high.",
        "The DASH menu includes walnuts and kidney beans.",
    ])
    assert relevant > 0.5 > unrelated, "re-ranker scores look wrong"
    return f"{config.RERANKER_MODEL} on {reranker.device}, AR question: relevant {relevant:.3f} > unrelated {unrelated:.3f}"


@check("ChromaDB read/write")
def _chroma():
    import chromadb
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        client = chromadb.PersistentClient(path=tmp)
        col = client.get_or_create_collection("smoke_test")
        col.add(ids=["a", "b"], documents=["aspirin", "insulin"],
                embeddings=[[1.0, 0.0], [0.0, 1.0]])
        hit = col.query(query_embeddings=[[0.9, 0.1]], n_results=1)
        assert hit["ids"][0][0] == "a"
        return f"chromadb {chromadb.__version__} OK"


if __name__ == "__main__":
    print("\nEnvironment check\n" + "-" * 60)
    for name, ok, detail in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    failed = [r for r in results if not r[1]]
    print("-" * 60)
    print("All checks passed." if not failed else f"{len(failed)} check(s) failed.")
    sys.exit(1 if failed else 0)
