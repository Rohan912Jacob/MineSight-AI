import streamlit as st
from src.conversation_memory import resolve_query
from src.embeddings import load_model
from src.semantic_search import load_search_data
from src.rag_pipeline import rag_query
from src.ollama_manager import ensure_ollama_running
from src.ui_components import display_assistant_response
from src.llm import MODEL_NAME
from src.dashboard import render_dashboard
from src.conversational_analytics import generate_analytics_response
from src.document_upload import render_document_manager


st.set_page_config(
    page_title="MineSight AI",
    page_icon="⛏️",
    layout="wide",
    initial_sidebar_state="expanded"
)


@st.cache_resource
def initialise_resources():

    model = load_model()

    embeddings, metadata = load_search_data(
        enriched=True
    )

    return model, embeddings, metadata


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

        ensure_ollama_running(MODEL_NAME)

        model, embeddings, metadata = initialise_resources()

except Exception as error:

    st.error(f"Initialisation failed: {error}")
    st.stop()

# Sidebar
with st.sidebar:

    page = st.radio(
        "Navigation",
        [
            "AI Assistant",
            "Production Analytics",
            "Document Management"
        ],
        label_visibility="collapsed"
    )

    st.divider()

    st.markdown("## ⛏️ MineSight AI")

    st.caption("Mining intelligence assistant")

    st.success("System online")

    documents = sorted({
        record["filename"]
        for record in metadata
    })

    col1, col2 = st.columns(2)

    with col1:
        st.metric("Reports", len(documents))

    with col2:
        st.metric("Records", len(metadata))

    st.divider()

    st.markdown("#### Document library")

    for document in documents:

        st.markdown(f"📄 `{document}`")

    st.divider()

    with st.expander("⚙️ AI configuration"):

        st.caption("Language model")
        st.write("Qwen3 4B Instruct")

        st.caption("Embedding model")
        st.write("all-MiniLM-L6-v2")

        st.caption("Embedding dimensions")
        st.write(embeddings.shape[1])

        st.caption("Retrieval method")
        st.write("Multi-query semantic search")

        st.caption("Inference")
        st.write("Local Ollama")

    st.divider()

if page == "Production Analytics":

    render_dashboard()

    st.stop()

if page == "Document Management":

    render_document_manager(model)

    st.stop()

# Initialise chat history
if "messages" not in st.session_state:
    st.session_state.messages = []


# Clear conversation
if st.sidebar.button("Clear conversation"):

    st.session_state.messages = []
    st.rerun()

# Suggested questions
selected_question = None

if not st.session_state.messages:

    st.subheader("What would you like to explore?")

    col1, col2 = st.columns(2)

    with col1:

        if st.button(
            "📊 Compare copper production",
            use_container_width=True
        ):
            selected_question = (
                "Compare copper production at Escondida, "
                "Antamina and Pampa Norte in FY25."
            )

        if st.button(
            "⛏️ Explore iron ore operations",
            use_container_width=True
        ):
            selected_question = (
                "Compare iron ore production at WAIO "
                "and Samarco in FY25."
            )

    with col2:

        if st.button(
            "💰 Analyse project expenditure",
            use_container_width=True
        ):
            selected_question = (
                "How much is BHP spending on Jansen Stage 1?"
            )

        if st.button(
            "📈 Review production guidance",
            use_container_width=True
        ):
            selected_question = (
                "What is BHP's copper production guidance "
                "for FY26?"
            )

# Display previous messages
for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        if message["role"] == "assistant" and "result" in message:

            display_assistant_response(
                message["result"]
            )

        else:

            st.markdown(message["content"])


# Accept user input
typed_question = st.chat_input(
    "Ask MineSight AI about production, operations or expenditure..."
)

query = selected_question or typed_question

if query:

    resolved_query = resolve_query(
        query,
        st.session_state.messages
    )

    with st.chat_message("user"):
        st.markdown(query)

    st.session_state.messages.append({
        "role": "user",
        "content": query
    })

    with st.chat_message("assistant"):

        try:

            with st.spinner("Analysing mining reports..."):

                # Attempt structured numerical analysis
                result = generate_analytics_response(
                    query=resolved_query,
                    metadata=metadata
                )

                # Fall back to the RAG pipeline
                if result is None:

                    result = rag_query(
                        query=resolved_query,
                        model=model,
                        embeddings=embeddings,
                        metadata=metadata
                    )

            display_assistant_response(result)

            st.session_state.messages.append({
                "role": "assistant",
                "content": result["answer"],
                "resolved_query": resolved_query,
                "result": result
            })

        except Exception as error:

            st.error(f"Unable to generate answer: {error}")