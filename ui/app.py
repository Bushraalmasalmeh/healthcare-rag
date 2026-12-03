"""Streamlit chat interface for the healthcare RAG assistant.

Run from the project root (venv activated, Ollama running):
    streamlit run ui/app.py
or double-click run.bat.
"""
import html
import re

import streamlit as st

from healthcare_rag import config
from healthcare_rag.generation import Answer, build_answerer
from healthcare_rag.ingestion.arabic import count_arabic
from healthcare_rag.knowledge_base import list_documents, rebuild_knowledge_base, save_upload

st.set_page_config(page_title="Healthcare RAG Assistant", page_icon="🩺", layout="centered")

# Every paragraph takes its direction from its own first letter: Arabic lines (answers, alerts,
# captions, disclaimers) become right-to-left, English lines stay left-to-right.
st.markdown("""<style>
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li,
[data-testid="stCaptionContainer"] p { unicode-bidi: plaintext; text-align: start; }
</style>""", unsafe_allow_html=True)

EXAMPLES = [
    "What is the DASH eating plan?",
    "What is the A1C goal for people with diabetes?",
    "ما هو داء السكري؟",
    "ما هو ضغط الدم الطبيعي؟",
    "How do I treat a broken arm?",
]
SOURCE_FILTERS = {"All languages": None, "Arabic sources only": "ar", "English sources only": "en"}


# ---- models (loaded once per server process) --------------------------------------------
@st.cache_resource(show_spinner="Loading models… the first start takes about a minute.")
def get_answerer():
    answerer = build_answerer()
    answerer.llm.warm_up()
    return answerer


# ---- rendering helpers -------------------------------------------------------------------
def is_rtl(text: str) -> bool:
    return count_arabic(text) > len(re.findall(r"[A-Za-z]", text))


def render_text(text: str, target=st) -> None:
    """Markdown, right-to-left when the text is mostly Arabic."""
    if is_rtl(text):
        safe = html.escape(text, quote=False)   # escape before allowing our own <div>
        target.markdown(f'<div dir="rtl" style="text-align: right">\n\n{safe}\n\n</div>', unsafe_allow_html=True)
    else:
        target.markdown(text)


def render_answer(answer: Answer, show_details: bool) -> None:
    if answer.safety_notice:
        st.error(answer.safety_notice, icon="🚨")
    render_text(answer.text)
    for warning in answer.warnings:
        if not (answer.refused and warning.startswith("No passage")):
            st.warning(warning, icon="⚠️")

    if answer.cited_sources:
        with st.expander(f"Sources ({len(answer.cited_sources)})"):
            for number, chunk in answer.cited_sources:
                st.markdown(f"**[{number}] {chunk.citation}** · relevance {chunk.score:.2f}")
                render_text(chunk.text.replace("\n", "  \n"))   # keep the source's line breaks
                st.divider()

    if show_details:
        with st.expander("Retrieval details"):
            t = answer.timings
            st.caption(" · ".join(f"{k.replace('_s', '')} {v:.1f}s" for k, v in t.items()))
            r = answer.retrieval
            st.caption(f"Re-ranked: {r.reranked} · cut-off {r.min_score} · "
                       f"{len(r.chunks)} passed, {len(r.rejected)} below cut-off")
            for chunk in (r.chunks + r.rejected)[:8]:
                passed = "✅" if chunk in r.chunks else "✖️"
                rerank = f"{chunk.rerank_score:.3f}" if chunk.rerank_score is not None else "-"
                st.text(f"{passed} rerank {rerank} · dense {chunk.dense_score:.3f} · {chunk.citation}")

    st.caption(answer.disclaimer)


def knowledge_base_panel(answerer) -> None:
    """Sidebar: documents currently loaded, plus uploading new ones (re-indexes automatically)."""
    with st.sidebar:
        st.divider()
        st.subheader("📚 Knowledge base")

        # results of the last upload, shown once after the page reloads
        for kind, text in st.session_state.pop("upload_messages", []):
            getattr(st, kind)(text)

        documents = list_documents()
        with st.expander(f"{len(documents)} documents loaded"):
            for doc in documents:
                st.markdown(f"**{doc['title']}**  \n`{doc['source']}` · {doc['language']} · {doc['pages']} pages")

        st.session_state.setdefault("uploader_key", 0)
        files = st.file_uploader("Add documents (PDF, DOCX, TXT, MD)", type=["pdf", "docx", "txt", "md"],
                                 accept_multiple_files=True, key=f"uploader_{st.session_state.uploader_key}")
        if files and st.button("Add to knowledge base", type="primary", use_container_width=True):
            messages = []
            with st.spinner("Checking the files…"):
                results = [save_upload(f.name, f.getvalue()) for f in files]
            added = [r for r in results if r.status == "added"]
            for r in results:
                if r.status == "added":
                    messages.append(("success", f"Added **{r.filename}** ({r.message})"))
                    messages += [("warning", f"{r.filename}: {w}") for w in r.warnings]
                elif r.status == "duplicate":
                    messages.append(("info", f"Skipped **{r.filename}**: {r.message}"))
                else:
                    messages.append(("error", f"Not added **{r.filename}**: {r.message}"))
            if added:
                with st.spinner(f"Updating the knowledge base with {len(added)} new document(s)…"):
                    summary = rebuild_knowledge_base(answerer.retriever.embedder, answerer.retriever.store)
                messages.append(("info", f"Knowledge base: {summary.documents} documents, {summary.chunks} "
                                         f"passages (updated in {summary.seconds:.0f}s). You can ask about the new "
                                         f"documents now."))
            st.session_state.upload_messages = messages
            st.session_state.uploader_key += 1      # clears the file picker
            st.rerun()
        st.caption("Files stay on this computer (data/raw). Scanned PDFs without text can't be read.")


# ---- sidebar -----------------------------------------------------------------------------
with st.sidebar:
    st.header("🩺 Healthcare RAG")
    st.caption("Answers come only from the indexed documents, with citations. "
               "Everything runs locally on this computer.")
    source_filter = SOURCE_FILTERS[st.selectbox("Sources", list(SOURCE_FILTERS))]
    show_details = st.toggle("Show retrieval details", value=False)

    st.subheader("Try an example")
    for example in EXAMPLES:
        if st.button(example, use_container_width=True):
            st.session_state.pending_question = example

    if st.button("Clear chat", type="secondary", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.caption(f"LLM: `{config.LLM_MODEL}` (Ollama)  \n"
               f"Embeddings: `{config.EMBEDDING_MODEL}`  \n"
               f"Re-ranker: `{config.RERANKER_MODEL if config.USE_RERANKER else 'off'}`")
    st.caption("Not a substitute for professional medical advice. In an emergency, call your local "
               "emergency number.")


# ---- main --------------------------------------------------------------------------------
st.title("Healthcare Assistant")
st.caption("Ask in English or Arabic · اسأل بالعربية أو الإنجليزية")

try:
    answerer = get_answerer()
except Exception as exc:  # most likely Ollama not running or models missing
    st.error(f"Could not start the assistant: {exc}\n\n"
             "Check that Ollama is running and that setup.bat has completed.")
    st.stop()

knowledge_base_panel(answerer)

if answerer.retriever.store.count() == 0:
    st.info("The knowledge base is empty. Add documents with **Add documents** in the sidebar, "
            "or put files in `data/raw` and run `python scripts/update_index.py`.")
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            render_text(message["content"])
        else:
            render_answer(message["answer"], show_details)

question = st.chat_input("Type your question… / اكتب سؤالك…")
question = question or st.session_state.pop("pending_question", None)

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        render_text(question)

    with st.chat_message("assistant"):
        placeholder = st.empty()
        streamed: list[str] = []

        def on_token(piece: str) -> None:
            streamed.append(piece)
            render_text("".join(streamed) + " ▌", placeholder)

        try:
            with st.spinner("Searching the documents…"):
                answer = answerer.answer(question, language_filter=source_filter, on_token=on_token)
        except Exception as exc:
            placeholder.empty()
            st.error(f"Something went wrong while answering: {exc}\n\nIs Ollama running?")
            st.stop()
        placeholder.empty()
        render_answer(answer, show_details)

    st.session_state.messages.append({"role": "assistant", "answer": answer})
