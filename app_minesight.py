import streamlit as st
from src.production_dashboard import render_dashboard
from uuid import uuid4
st.set_page_config(
    page_title="MineSight AI",
    page_icon="⛏️",
    layout="wide",
    initial_sidebar_state="expanded",
)
with st.sidebar:
    st.markdown("## ⛏️ MineSight AI")
    st.caption("Mining intelligence assistant")
    page = st.radio(
        "Navigation",
        ["Production Analytics", "AI Assistant", "Report Explorer", "Document Management"],
        label_visibility="collapsed",
    )
    st.divider()

if page == "Report Explorer":
    from src.report_explorer import render_explorer
    render_explorer()
    st.stop()

if page == "Production Analytics":
    st.sidebar.markdown("#### Reporting library")
    st.sidebar.caption("Local SQLite snapshot and verified report extracts")
    st.sidebar.caption("This view reflects the last successful database build.")
    render_dashboard()
    st.stop()

from src.embeddings import load_model
from src.index_manager import load_combined_index
from src.company_search import ask, catalogue
from src.conversation_state import (
    ConversationState,
    resolve_conversation,
    update_clarification_state
)
from src.company_search import ROUTER_VERSION
from src.multi_upload import render_document_manager
from src.ollama_manager import ensure_ollama_running
from src.ui_components import display_assistant_response
from src.llm import MODEL_NAME


@st.cache_resource
def cached_model():
    return load_model()

@st.cache_resource(ttl=300)
def cached_ollama_status(model_name):
    """Check Ollama availability every five minutes."""

    return ensure_ollama_running(model_name)


st.html("""
<div style="margin-bottom: 28px;">
    <div style="font-size: 44px;
                font-weight: 750;
                letter-spacing: -1.5px;
                color: #E2E8F0;">
        Mine<span style="color: #F59E42;">Sight</span> AI
    </div>

    <div style="color: #94A3B8;
                font-size: 16px;
                margin-top: 5px;">
        Explore mining reports, compare operations
        and uncover insights with AI.
    </div>
</div>
""")


# Initialise application resources
try:

    with st.spinner("Initialising MineSight AI..."):

        if page == "AI Assistant":
            cached_ollama_status(MODEL_NAME)

        model = cached_model()
        embeddings, metadata = load_combined_index()
        docs = catalogue(metadata)

except Exception as error:

    st.error(f"Initialisation failed: {error}")
    st.stop()


with st.sidebar:
    st.success(f"System online · Router {ROUTER_VERSION}")

    documents = sorted({record["filename"] for record in metadata})

    col1, col2 = st.columns(2)

    with col1:
        st.metric("Reports", len(documents))

    with col2:
        st.metric("Records", len(metadata))

    st.divider()

    st.markdown("#### Document library")

    for document in documents:

        st.text(docs[document]["original_filename"])

    st.divider()

    with st.expander("⚙️ AI configuration"):

        st.caption("Language model")
        st.write("Qwen3 4B Instruct")

        st.caption("Embedding model")
        st.write("all-MiniLM-L6-v2")

        st.caption("Embedding dimensions")
        st.write(embeddings.shape[1])

        st.caption("Retrieval method")
        st.write("SQLite and hybrid retrieval")

        st.caption("Inference")
        st.write("Local Ollama")

    st.divider()

if page == "Document Management":
    render_document_manager(model)
    st.stop()

# Initialise chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

if "conversation_state" not in st.session_state:
    st.session_state.conversation_state = ConversationState()

# Clear conversation
if st.sidebar.button("Clear conversation"):

    st.session_state.messages = []

    st.session_state.conversation_state.reset()

    st.rerun()
# Suggested questions
selected_question = None

if not st.session_state.messages:

    st.subheader("What would you like to explore?")

    col1, col2 = st.columns(2)

    with col1:

        if st.button("📊 Compare copper production", use_container_width=True):
            selected_question = (
                "Compare copper production at Escondida, "
                "Antamina and Pampa Norte in FY25."
            )

        if st.button("⛏️ Explore iron ore operations", use_container_width=True):
            selected_question = (
                "Compare iron ore production at WAIO " "and Samarco in FY25."
            )

    with col2:

        if st.button("💰 Analyse project expenditure", use_container_width=True):
            selected_question = "How much is BHP spending on Jansen Stage 1?"

        if st.button("📈 Review production guidance", use_container_width=True):
            selected_question = "What is BHP's copper production guidance " "for FY26?"

# Display previous messages
for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        if message["role"] == "assistant" and "result" in message:

            display_assistant_response(message["result"])

        else:

            st.markdown(message["content"])


# Accept user input
typed_question = st.chat_input(
    "Ask MineSight AI about production, operations or expenditure..."
)

query = selected_question or typed_question

if query:
    resolved_query = resolve_conversation(
    query,
    st.session_state.messages,
    docs,
    st.session_state.conversation_state
)

    with st.sidebar.expander("Conversation state"):

        state = st.session_state.conversation_state

        st.json({
            "intent": state.intent,
            "companies": state.companies,
            "original_question": state.original_question,
            "resolved_question": state.resolved_question,
            "pending_clarification": state.pending_clarification
        })

    with st.chat_message("user"):
        st.markdown(query)

    st.session_state.messages.append({"role": "user", "content": query})

    with st.chat_message("assistant"):

        try:

            with st.spinner("Analysing mining reports..."):

                result = ask(resolved_query, model, embeddings, metadata, docs)
                update_clarification_state(
                    st.session_state.conversation_state,
                    resolved_query,
                    result
                )
                result.setdefault(
                "response_id",
                uuid4().hex
                )
            display_assistant_response(result)

            st.session_state.messages.append(
                {
                    "role": "assistant",
                    "content": result["answer"],
                    "resolved_query": resolved_query,
                    "result": result,
                }
            )

        except Exception as error:

            st.error(f"Unable to generate answer: {error}")
