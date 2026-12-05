"""Streamlit chat interface for the healthcare RAG assistant.

Run from the project root (venv activated, Ollama running):
    streamlit run ui/app.py
or double-click run.bat.

Design: the header is a bilingual sign in the style of Gulf hospital wayfinding (English left,
Arabic right, white on pine green). Everything else stays quiet so answers and their sources
are what people read. System fonts only: no web fonts are fetched, nothing leaves the machine.
"""
import html
import re

import streamlit as st

from healthcare_rag import config
from healthcare_rag.generation import Answer, build_answerer
from healthcare_rag.ingestion.arabic import count_arabic
from healthcare_rag.knowledge_base import list_documents, rebuild_knowledge_base, save_upload
from healthcare_rag.monitoring import QueryLogger

st.set_page_config(page_title="Health questions | أسئلة صحية", page_icon="🩺", layout="centered",
                   initial_sidebar_state="expanded")

CSS = """
<style>
:root {
  --pine: #00594F;        /* signage green: header plate, citation marks, source edges */
  --pine-tint: #DCEBE6;
  --paper: #FBFCFA;       /* cool white page */
  --mist: #EEF3F1;        /* sidebar and user messages */
  --ink: #1C2B2A;
  --muted: #5B6B68;
  --line: #C9D8D3;
  --alarm: #B42318;
  --amber-bg: #FFF4DB;
  --amber-ink: #5A4300;
  --amber-line: #D4A017;
}
.stApp { background: var(--paper); color: var(--ink); }
.stApp, .stApp p, .stApp li, .stApp label, .stApp button, .stApp input, .stApp textarea,
.stApp h1, .stApp h2, .stApp h3 {
  font-family: "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, "Noto Sans Arabic",
               "Geeza Pro", sans-serif;
}
[data-testid="stSidebar"] { background: var(--mist); border-right: 1px solid var(--line); }
[data-testid="stHeader"] { background: transparent; }

/* every paragraph takes its direction from its own first letter (Arabic RTL, English LTR) */
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li,
[data-testid="stCaptionContainer"] p, .stButton button p { unicode-bidi: plaintext; text-align: start; }

/* ---- the bilingual sign ---- */
.sign {
  display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 1.4rem;
  background: var(--pine); color: #fff; border-radius: 6px;
  padding: 1.3rem 1.6rem; margin: 0.5rem 0 1.6rem;
}
.sign-rule { width: 1px; align-self: stretch; background: rgba(255, 255, 255, 0.35); }
.sign-title { font-family: "Segoe UI Variable Display", "Segoe UI", system-ui, sans-serif;
  font-size: 1.85rem; font-weight: 600; line-height: 1.15; letter-spacing: -0.01em; }
.sign-ar { text-align: right; }
.sign-ar .sign-title { font-family: "Sakkal Majalla", "Traditional Arabic", "Segoe UI", "Geeza Pro", serif;
  font-size: 2.5rem; font-weight: 700; line-height: 1; letter-spacing: 0; }
.sign-sub { margin-top: 0.35rem; font-size: 0.92rem; line-height: 1.45; color: rgba(255, 255, 255, 0.85); }
.sign-ar .sign-sub { font-size: 1rem; }
@media (max-width: 640px) {
  .sign { grid-template-columns: 1fr; gap: 0.8rem; }
  .sign-rule { width: auto; height: 1px; }
}

/* ---- empty state ---- */
.lead { color: var(--muted); font-size: 0.98rem; line-height: 1.55; margin: 0 0 0.6rem; }
.lead[dir="rtl"] { font-size: 1.05rem; }
.stButton button { justify-content: flex-start; border: 1px solid var(--line); background: #fff;
  color: var(--ink); border-radius: 6px; }
.stButton button:hover { border-color: var(--pine); color: var(--pine); }
.stButton button:focus-visible { outline: 2px solid var(--pine); outline-offset: 2px; }
/* the Arabic column of example questions reads right-to-left */
[class*="st-key-ex_ar_"] button { direction: rtl; }
.stButton button[kind="primary"] { background: var(--pine); border-color: var(--pine); color: #fff;
  justify-content: center; }

/* ---- answers ---- */
.answer { font-size: 1.02rem; line-height: 1.65; width: 100%; max-width: 70ch; }
.answer[dir="rtl"] { font-size: 1.1rem; line-height: 1.9; margin-left: auto; }   /* Arabic sits on the right */
/* Streamlit sets text-align:left on paragraphs; our blocks follow their own direction instead */
.answer[dir="rtl"], .source[dir="rtl"], .disclaimer[dir="rtl"], .lead[dir="rtl"] { text-align: right; }
.answer p, .answer li, .source p, .source li { text-align: inherit !important; }
.cite { display: inline-block; min-width: 1.4em; padding: 0 0.3em; margin: 0 0.12em;
  font-size: 0.72em; font-weight: 600; line-height: 1.55; text-align: center; vertical-align: 0.3em;
  color: var(--pine); background: var(--pine-tint); border-radius: 4px; }
.alert-emergency { background: var(--alarm); color: #fff; font-weight: 600; line-height: 1.6;
  padding: 0.85rem 1.1rem; border-radius: 6px; margin-bottom: 0.8rem; }
.note { background: var(--amber-bg); color: var(--amber-ink); border-inline-start: 3px solid var(--amber-line);
  padding: 0.45rem 0.8rem; margin: 0.5rem 0; font-size: 0.88rem; line-height: 1.5; border-radius: 4px; }
.disclaimer { color: var(--muted); font-size: 0.8rem; line-height: 1.5; margin-top: 0.4rem; }

/* ---- sources ---- */
.source { border-inline-start: 3px solid var(--pine); padding: 0.1rem 0.9rem; margin: 0.4rem 0 1.1rem;
  font-size: 0.92rem; line-height: 1.6; }
.source[dir="rtl"] { font-size: 1rem; line-height: 1.85; }
.source-head { font-weight: 600; color: var(--ink); margin-bottom: 0.2rem; text-align: left; }
.source-match { font-weight: 400; color: var(--muted); margin-inline-start: 0.5rem; }

/* ---- documents list in the sidebar ---- */
.doc { padding: 0.35rem 0; border-bottom: 1px solid var(--line); font-size: 0.86rem; line-height: 1.4; }
.doc:last-child { border-bottom: none; }
.doc-meta { color: var(--muted); font-size: 0.78rem; }

@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

EXAMPLES_EN = ["What is the A1C goal for people with diabetes?", "What is the DASH eating plan?"]
EXAMPLES_AR = ["ما هو داء السكري؟", "ما هو ضغط الدم الطبيعي؟"]
ANSWER_FROM = {"All documents": None, "Arabic documents only": "ar", "English documents only": "en"}
LANGUAGE_NAMES = {"ar": "Arabic", "en": "English", "mixed": "Arabic and English", "unknown": "unknown language"}
CITE_RE = re.compile(r"\[(\d+)\]")


# ---- models (loaded once per server process) --------------------------------------------
@st.cache_resource(show_spinner="Loading the models. The first start takes about a minute.")
def get_answerer():
    answerer = build_answerer()
    answerer.warm_up()
    return answerer


@st.cache_resource
def get_logger() -> QueryLogger:
    return QueryLogger()   # privacy-safe usage log: no question or answer text by default


# ---- rendering helpers -------------------------------------------------------------------
def is_rtl(text: str) -> bool:
    return count_arabic(text) > len(re.findall(r"[A-Za-z]", text))


def direction(text: str) -> str:
    return "rtl" if is_rtl(text) else "ltr"


def rich(text: str) -> str:
    """Escape HTML, keep Markdown, and turn [1] into small citation marks."""
    return CITE_RE.sub(r'<span class="cite">\1</span>', html.escape(text, quote=False))


def block(css_class: str, text: str, target=st, head: str = "") -> None:
    """A Markdown block in a styled <div>, right-to-left when the text is mostly Arabic."""
    target.markdown(f'<div class="{css_class}" dir="{direction(text)}">\n\n{head}{rich(text)}\n\n</div>',
                    unsafe_allow_html=True)


def render_answer(answer: Answer, show_details: bool) -> None:
    if answer.safety_notice:
        st.markdown(f'<div class="alert-emergency" dir="{direction(answer.safety_notice)}" role="alert">'
                    f'{html.escape(answer.safety_notice)}</div>', unsafe_allow_html=True)
    block("answer", answer.text)
    for warning in answer.warnings:
        if not (answer.refused and warning.startswith("No passage")):
            st.markdown(f'<div class="note">{html.escape(warning)}</div>', unsafe_allow_html=True)

    if answer.cited_sources:
        label = "Source" if len(answer.cited_sources) == 1 else f"Sources ({len(answer.cited_sources)})"
        with st.expander(label):
            for number, chunk in answer.cited_sources:
                head = (f'<div class="source-head" dir="ltr"><span class="cite">{number}</span> '
                        f'{html.escape(chunk.citation)}'
                        f'<span class="source-match">match {chunk.score:.2f}</span></div>\n\n')
                block("source", chunk.text.replace("\n", "  \n"), head=head)

    if show_details:
        with st.expander("How this answer was found"):
            t = answer.timings
            st.caption(", ".join(f"{k.replace('_s', '')} {v:.1f}s" for k, v in t.items()))
            r = answer.retrieval
            st.caption(f"{len(r.chunks)} passages used, {len(r.rejected)} below the relevance cut-off "
                       f"of {r.min_score}{' (re-ranked)' if r.reranked else ''}")
            for chunk in (r.chunks + r.rejected)[:8]:
                used = "used" if chunk in r.chunks else "not used"
                rerank = f"{chunk.rerank_score:.3f}" if chunk.rerank_score is not None else "-"
                st.text(f"{used:9} re-rank {rerank}  vector {chunk.dense_score:.3f}  {chunk.citation}")

    st.markdown(f'<div class="disclaimer" dir="{direction(answer.disclaimer)}">{html.escape(answer.disclaimer)}</div>',
                unsafe_allow_html=True)


def knowledge_base_panel(answerer) -> None:
    """Sidebar: documents currently loaded, plus uploading new ones (re-indexes automatically)."""
    with st.sidebar:
        st.subheader("Your documents")

        # results of the last upload, shown once after the page reloads
        for kind, text in st.session_state.pop("upload_messages", []):
            getattr(st, kind)(text)

        documents = list_documents()
        with st.expander(f"{len(documents)} documents in use"):
            rows = "".join(
                f'<div class="doc"><div dir="{direction(d["title"])}">{html.escape(d["title"])}</div>'
                f'<div class="doc-meta">{html.escape(d["source"])}<br>{LANGUAGE_NAMES.get(d["language"], d["language"])}, '
                f'{d["pages"]} pages</div></div>' for d in documents)
            st.markdown(rows or "No documents yet.", unsafe_allow_html=True)

        st.session_state.setdefault("uploader_key", 0)
        files = st.file_uploader("Add documents", type=["pdf", "docx", "txt", "md"], accept_multiple_files=True,
                                 key=f"uploader_{st.session_state.uploader_key}",
                                 help="Text-based PDF, Word (.docx), TXT or MD, in Arabic or English.")
        if files and st.button("Add to knowledge base", type="primary", use_container_width=True):
            messages = []
            with st.spinner("Checking the files"):
                results = [save_upload(f.name, f.getvalue()) for f in files]
            added = [r for r in results if r.status == "added"]
            for r in results:
                if r.status == "added":
                    messages.append(("success", f"Added {r.filename} ({r.message})"))
                    messages += [("warning", f"{r.filename}: {w}") for w in r.warnings]
                elif r.status == "duplicate":
                    messages.append(("info", f"Skipped {r.filename}: {r.message}"))
                else:
                    messages.append(("error", f"Not added {r.filename}: {r.message}"))
            if added:
                with st.spinner(f"Adding {len(added)} document(s) to the knowledge base"):
                    summary = rebuild_knowledge_base(answerer.retriever.embedder, answerer.retriever.store)
                messages.append(("info", f"Ready: {summary.documents} documents in use. You can ask about the "
                                         f"new documents now."))
            st.session_state.upload_messages = messages
            st.session_state.uploader_key += 1      # clears the file picker
            st.rerun()
        st.caption("Files stay on this computer. Scanned PDFs without selectable text can't be read.")


# ---- sidebar: settings -------------------------------------------------------------------
with st.sidebar:
    answer_from = ANSWER_FROM[st.selectbox("Answer from", list(ANSWER_FROM))]
    show_details = st.toggle("Show how each answer was found", value=False)
    if st.button("New conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()
    st.divider()


# ---- header: the bilingual sign ----------------------------------------------------------
st.markdown("""
<div class="sign" role="banner">
  <div class="sign-en" lang="en">
    <div class="sign-title">Health questions</div>
    <div class="sign-sub">Answers come only from your documents, with the page they came from.</div>
  </div>
  <div class="sign-rule" aria-hidden="true"></div>
  <div class="sign-ar" lang="ar" dir="rtl">
    <div class="sign-title">أسئلة صحية</div>
    <div class="sign-sub">الإجابات من مستنداتك فقط، مع الصفحة التي جاءت منها.</div>
  </div>
</div>
""", unsafe_allow_html=True)

try:
    answerer = get_answerer()
except Exception as exc:  # most likely Ollama not running or models missing
    st.error(f"The assistant could not start: {exc}\n\n"
             "Start the Ollama app, check that setup.bat finished, then reload this page.")
    st.stop()

knowledge_base_panel(answerer)
with st.sidebar:
    st.divider()
    st.caption(f"Runs on this computer with {config.LLM_MODEL} (Qwen2.5-3B), {config.EMBEDDING_MODEL} and "
               f"{config.RERANKER_MODEL if config.USE_RERANKER else 'no re-ranker'}. Not a substitute for "
               "professional medical advice. In an emergency, call your local emergency number.")

if answerer.retriever.store.count() == 0:
    st.info("No documents yet. Add PDF or Word files with **Add documents** in the sidebar, then ask a question.")
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []

# empty state: example questions, English on the left and Arabic on the right like the sign
if not st.session_state.messages:
    col_en, col_ar = st.columns(2, gap="large")
    with col_en:
        st.markdown('<p class="lead">Ask in English or Arabic. If your documents don\'t cover it, '
                    'you\'ll be told so.</p>', unsafe_allow_html=True)
        for i, q in enumerate(EXAMPLES_EN):
            if st.button(q, key=f"ex_en_{i}", use_container_width=True):
                st.session_state.pending_question = q
    with col_ar:
        st.markdown('<p class="lead" dir="rtl">اسأل بالعربية أو بالإنجليزية. إذا لم تغطِّ مستنداتك السؤال '
                    'فستعرف ذلك.</p>', unsafe_allow_html=True)
        for i, q in enumerate(EXAMPLES_AR):
            if st.button(q, key=f"ex_ar_{i}", use_container_width=True):
                st.session_state.pending_question = q

for message in st.session_state.messages:
    with st.chat_message(message["role"], avatar=":material/person:" if message["role"] == "user"
                         else ":material/medical_information:"):
        if message["role"] == "user":
            block("answer", message["content"])
        else:
            render_answer(message["answer"], show_details)

question = st.chat_input("Ask a question / اكتب سؤالك")
question = question or st.session_state.pop("pending_question", None)

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user", avatar=":material/person:"):
        block("answer", question)

    with st.chat_message("assistant", avatar=":material/medical_information:"):
        placeholder = st.empty()
        streamed: list[str] = []

        def on_token(piece: str) -> None:
            streamed.append(piece)
            block("answer", "".join(streamed) + " ▌", target=placeholder)

        try:
            with st.spinner("Searching your documents"):
                answer = answerer.answer(question, language_filter=answer_from, on_token=on_token)
        except Exception as exc:
            placeholder.empty()
            st.error(f"The answer could not be generated: {exc}\n\nCheck that the Ollama app is running, then ask again.")
            st.stop()
        placeholder.empty()
        render_answer(answer, show_details)
        get_logger().log(answer, channel="ui")

    st.session_state.messages.append({"role": "assistant", "answer": answer})
    st.rerun()   # redraw without the example questions
