import streamlit as st


def display_sources(sources):
    """Display expandable document evidence."""

    if not sources:
        return

    with st.expander(
        f"📚 View retrieved sources ({len(sources)})",
        expanded=False
    ):

        for index, source in enumerate(sources, start=1):

            st.markdown(
                f"**[{index}] {source['filename']}**"
            )

            st.caption(
                f"Page {source['page_number']}  •  "
                f"{source['content_type'].title()}  •  "
                f"Similarity: {source['score']:.4f}"
            )

            st.text(source["text"])

            if index < len(sources):
                st.divider()

def display_performance(result):
    """Display generation and retrieval performance."""

    if result.get("finish_reason") == "metadata_lookup":

        st.caption("⚡ Direct knowledge base lookup")
        return

    with st.expander(
        "⚡ Performance metrics",
        expanded=False
    ):

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric(
                "Response time",
                f"{result['total_time']:.2f}s"
            )

        with col2:
            st.metric(
                "Generation speed",
                f"{result['tokens_per_second']:.1f} t/s"
            )

        with col3:
            st.metric(
                "Retrieved records",
                len(result["sources"])
            )

        st.divider()

        col4, col5, col6 = st.columns(3)

        with col4:
            st.metric(
                "Input tokens",
                result["input_tokens"]
            )

        with col5:
            st.metric(
                "Output tokens",
                result["output_tokens"]
            )

        with col6:
            st.metric(
                "Retrieval time",
                f"{result['retrieval_time'] * 1000:.1f} ms"
            )

def display_assistant_response(result):
    """Render a complete assistant response."""

    st.markdown(result["answer"])

    display_sources(result["sources"])

    display_performance(result)