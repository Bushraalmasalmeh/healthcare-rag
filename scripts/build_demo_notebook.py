"""Build and run notebooks/demo.ipynb so GitHub shows real answers without installing anything.

Usage (from the project root, venv activated, Ollama running):
    pip install -e .[notebook]
    python scripts/build_demo_notebook.py

The notebook is executed top to bottom and saved with its outputs. Diagnostic output (progress
bars, library warnings) is removed so the saved notebook contains no local file paths.
"""
import re
import sys
from datetime import date

import nbformat
from nbclient import NotebookClient
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

from healthcare_rag import config

OUT = config.BASE_DIR / "notebooks" / "demo.ipynb"

SETUP = '''import logging, os, warnings
os.environ["HF_HUB_OFFLINE"] = "1"                 # use the cached models, no network calls
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["TRANSFORMERS_VERBOSITY"] = "error"
warnings.filterwarnings("ignore")
logging.disable(logging.WARNING)

from healthcare_rag.generation import build_answerer
from healthcare_rag.knowledge_base import list_documents

answerer = build_answerer()      # bge-m3 embeddings + bge-reranker-v2-m3 + ChromaDB + Qwen2.5-3B in Ollama
answerer.llm.warm_up()

print("Documents the assistant answers from:")
for d in list_documents():
    lang = {"en": "English", "ar": "Arabic"}.get(d["language"], d["language"])
    print(f"  - {d['title']}  ({d['source']}, {lang}, {d['pages']} pages)")'''

SHOW = '''import re, textwrap

def matching_sentence(passage, answer):
    """The line of the source passage that shares the most words with the answer."""
    words = set(re.findall(r"\\w+", answer.lower()))
    lines = [line for line in passage.split("\\n") if line.strip()]
    return max(lines, key=lambda line: len(words & set(re.findall(r"\\w+", line.lower()))))

def ask(question):
    """Ask the assistant and print the answer the way the chat shows it."""
    a = answerer.answer(question)
    print(f"Question: {question}\\n")
    if a.safety_notice:
        print(f"URGENT: {a.safety_notice}\\n")
    print(a.text)
    if a.cited_sources:
        print("\\nSources:")
        for n, chunk in a.cited_sources:
            print(f"  [{n}] {chunk.citation}  (relevance {chunk.score:.2f})")
            quote = matching_sentence(chunk.text, a.text)
            print(textwrap.indent(textwrap.fill(f'"{quote}"', 100), "      "))
    for w in a.warnings:
        if not (a.refused and w.startswith("No passage")):
            print(f"\\n  Warning: {w}")
    print(f"\\n({a.timings['total_s']:.1f} s)")'''

EVAL = '''import json
results = json.load(open("evaluation/results/results.json", encoding="utf-8"))
s = results["summary"]
rows = [
    ("Correct source retrieved (top 5)", s["retrieval_hit_at_cutoff"]),
    ("Answerable questions answered", s["answered"]),
    ("Key facts present in the answer", s["fact_recall"]),
    ("Answer sentences supported by sources", s["faithfulness"]),
    ("Answer in the question's language", s["language_correct"]),
    ("Off-topic questions answered \\"I don't know\\"", s["unanswerable_refused"]),
    ("Emergencies detected", s["emergency_detected"]),
    ("False emergency alarms", s["false_emergency"]),
]
for name, value in rows:
    print(f"{name:45} {value:>6}")
print(f"\\nQuestions: {s['counts']}")'''

EXAMPLES = [
    ("## 1. An English question\nThe answer quotes the booklet and cites it with `[1]`.",
     "What is the A1C goal for people with diabetes?"),
    ("## 2. An Arabic question\nArabic questions get Arabic answers, here from an Arabic leaflet.",
     "ما هو داء السكري؟"),
    ("## 3. Arabic question, English source\nThe source is the English NIH booklet; the answer is written in Arabic.",
     "ما هو هدف ضغط الدم لمعظم مرضى السكري؟"),
    ("## 4. English question, Arabic source\n"
     "The answer comes from an Arabic brochure (150 minutes a week). Its PDF text is garbled next to that "
     "number, and in one evaluation run the model answered 170 instead. When an answer contains a number "
     "that is not in its sources, the assistant adds a warning, so such a slip is visible.",
     "How many minutes of walking per week help prevent high blood pressure?"),
    ("## 5. A question the documents don't cover\n"
     "Nothing passes the relevance cut-off, so the language model is not even called.",
     "How do I treat a broken arm?"),
    ("## 6. A possible emergency\nAn urgent-care notice comes first, whatever the documents contain.",
     "I have chest pain and my left arm feels numb. What should I do?"),
]


def build() -> nbformat.NotebookNode:
    cells = [
        new_markdown_cell(
            "# Healthcare RAG: demo with real answers\n\n"
            "A local assistant that answers health questions in **Arabic and English** using only a set of "
            "documents, and cites the page each answer comes from. Everything below was run on a laptop "
            f"(RTX 4050, 6 GB) on {date.today():%d %B %Y}; the outputs are saved so you can read them here "
            "without installing anything.\n\n"
            "How it works: question → vector search (bge-m3) → re-ranking (bge-reranker-v2-m3) → relevance "
            "cut-off → answer by Qwen2.5-3B in Ollama, allowed to use only the retrieved passages.\n\n"
            "> Not a substitute for professional medical advice."),
        new_markdown_cell("## Setup\nLoad the models and list the documents."),
        new_code_cell(SETUP),
        new_code_cell(SHOW),
    ]
    for text, question in EXAMPLES:
        cells += [new_markdown_cell(text), new_code_cell(f"ask({question!r})")]
    cells += [
        new_markdown_cell("## Evaluation on 36 test questions\nFrom `evaluation/results/results.json` "
                          "(see `evaluation/results/report.md` for details)."),
        new_code_cell(EVAL),
        new_markdown_cell(
            "## Run it yourself\n"
            "1. Install [Python 3.10+](https://www.python.org/downloads/) and [Ollama](https://ollama.com/download).\n"
            "2. Double-click `setup.bat`.\n"
            "3. Put your PDF or Word documents in `data/raw/` (or use the upload button in the chat).\n"
            "4. Double-click `run.bat` for the chat, or `run_api.bat` for the HTTP API."),
    ]
    nb = new_notebook(cells=cells)
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    return nb


def scrub(nb: nbformat.NotebookNode) -> None:
    """Drop stderr output and execution metadata; fail if a local path slipped through."""
    for cell in nb.cells:
        if cell.cell_type != "code":
            continue
        cell.outputs = [o for o in cell.outputs if not (o.output_type == "stream" and o.name == "stderr")]
        cell.metadata.pop("execution", None)
    text = nbformat.writes(nb)
    if re.search(r"[A-Za-z]:\\\\Users|/home/|/Users/", text):
        raise SystemExit("A local file path appears in the notebook outputs; not saving.")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    nb = build()
    print("Running the notebook (loads the models, about 1-2 minutes)...")
    NotebookClient(nb, timeout=600, kernel_name="python3",
                   resources={"metadata": {"path": str(config.BASE_DIR)}}).execute()
    scrub(nb)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(nb, OUT)
    print(f"Saved {OUT.relative_to(config.BASE_DIR)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
