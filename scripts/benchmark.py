"""Measure where the time goes: model loading, query embedding, vector search, re-ranking, generation.

Usage (from the project root, venv activated):
    python scripts/benchmark.py                 # retrieval + generation (Ollama must be running)
    python scripts/benchmark.py --no-llm        # retrieval only
    python scripts/benchmark.py --candidates 10 # compare re-ranking fewer candidates
"""
import argparse
import statistics
import sys
import time

from healthcare_rag import config

QUESTIONS = [
    "What is the A1C goal for people with diabetes?",
    "What daily sodium levels does the DASH eating plan use?",
    "ما هو داء السكري؟",
    "ما هو ضغط الدم الطبيعي لمعظم الناس؟",
    "How many minutes of walking per week help prevent high blood pressure?",
    "How do I treat a broken arm?",
]


def timed(fn, *args, **kwargs):
    start = time.perf_counter()
    result = fn(*args, **kwargs)
    return result, time.perf_counter() - start


def ms(values):
    return f"median {1000 * statistics.median(values):6.0f} ms   max {1000 * max(values):6.0f} ms"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--candidates", type=int, default=config.RETRIEVAL_CANDIDATE_K)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    from healthcare_rag.indexing import SentenceTransformerEmbedder, VectorStore
    from healthcare_rag.retrieval import CrossEncoderReranker, build_where

    print("Cold start")
    embedder, t = timed(SentenceTransformerEmbedder)
    print(f"  load embedding model       {t:6.1f} s")
    reranker, t = timed(CrossEncoderReranker)
    print(f"  load re-ranker             {t:6.1f} s")
    _, t = timed(embedder.embed_query, "warm up")
    print(f"  first embedding (GPU init) {t:6.2f} s")
    _, t = timed(reranker.score, "warm up", ["warm up passage"])
    print(f"  first re-rank (GPU init)   {t:6.2f} s")

    store = VectorStore()
    collection = store._collection(embedder)
    embed_t, search_t, rerank_t = [], [], []
    for _ in range(args.rounds):
        for q in QUESTIONS:
            vector, t = timed(embedder.embed_query, q)
            embed_t.append(t)
            result, t = timed(collection.query, query_embeddings=[vector], n_results=args.candidates,
                              where=build_where(), include=["documents", "metadatas"])
            search_t.append(t)
            passages = [f'{m["title"]}\n\n{d}' for d, m in zip(result["documents"][0], result["metadatas"][0])]
            _, t = timed(reranker.score, q, passages)
            rerank_t.append(t)

    print(f"\nRetrieval per question ({len(embed_t)} runs, {args.candidates} candidates re-ranked)")
    print(f"  embed question   {ms(embed_t)}")
    print(f"  vector search    {ms(search_t)}")
    print(f"  re-rank          {ms(rerank_t)}")

    if not args.no_llm:
        from healthcare_rag.generation import OllamaChatModel, RAGAnswerer
        from healthcare_rag.retrieval import Retriever

        llm = OllamaChatModel()
        _, t = timed(llm.warm_up)
        print(f"\nLLM warm-up (load into GPU if not loaded) {t:.1f} s")
        answerer = RAGAnswerer(Retriever(store, embedder, reranker, candidate_k=args.candidates), llm)
        first_token, totals, tokens_per_s = [], [], []
        for q in QUESTIONS:
            pieces, marks = [], []
            start = time.perf_counter()
            answer = answerer.answer(q, on_token=lambda p: (pieces.append(p), marks.append(time.perf_counter())))
            if answer.refused and not answer.sources:
                continue                      # refused before the LLM: no generation to time
            gen_start = start + answer.timings["retrieval_s"]
            first_token.append(marks[0] - gen_start)
            totals.append(answer.timings["total_s"])
            duration = marks[-1] - marks[0]
            if duration > 0:
                tokens_per_s.append(len(pieces) / duration)
        print(f"Generation ({len(totals)} answered questions)")
        print(f"  time to first word   {ms(first_token)}")
        print(f"  whole answer         {ms(totals)}")
        if tokens_per_s:
            print(f"  speed                median {statistics.median(tokens_per_s):.0f} tokens/s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
