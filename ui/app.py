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

if answerer.retriever.store.count() == 0:
    st.error("The document index is empty. Build it with:\n\n"
             "`python scripts/ingest.py` → `python scripts/chunk.py` → `python scripts/build_index.py`")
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
