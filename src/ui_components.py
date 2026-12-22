import streamlit as st
import pandas as pd

from src.charts import (
    production_chart,
    growth_chart
)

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

def display_analytics_response(result):
    """Render interactive analytical chat responses."""

    df = pd.DataFrame(result["data"])

    response_id = result["response_id"]

    commodity = result["commodity"]

    unit = result["unit"]

    st.markdown(
        f"### FY25 {commodity} Production Comparison"
    )

    st.markdown(result["answer"])

    # Prepare display table
    display_df = df[
        [
            "operation",
            "fy25_production",
            "yoy_change"
        ]
    ].copy()

    display_df.columns = [
        "Operation",
        f"Production ({unit})",
        "YoY Change"
    ]

    styled_df = display_df.style.format({
        f"Production ({unit})": "{:,.1f}",
        "YoY Change": "{:+.1f}%"
    }).map(
        lambda value: (
            "color: #22C55E"
            if value > 0
            else "color: #EF4444"
            if value < 0
            else "color: #94A3B8"
        ),
        subset=["YoY Change"]
    )

    st.dataframe(
        styled_df,
        hide_index=True,
        use_container_width=True
    )

    # Interactive visualisations
    tab1, tab2 = st.tabs([
        "Production Volume",
        "Year-on-Year Growth"
    ])

    with tab1:

        st.plotly_chart(
            production_chart(df),
            use_container_width=True,
            theme=None,
            key=f"production_{response_id}"
        )

    with tab2:

        st.plotly_chart(
            growth_chart(df),
            use_container_width=True,
            theme=None,
            key=f"growth_{response_id}"
        )

    st.caption(
        "Figures are presented as reported by BHP. "
        "Ownership and reporting bases may differ."
    )

    # Source references
    with st.expander("📚 Data sources"):

        sources = df[
            [
                "filename",
                "page_number",
                "table_number"
            ]
        ].drop_duplicates()

        for _, source in sources.iterrows():

            st.markdown(
                f"**{source['filename']}** — "
                f"Page {source['page_number']}, "
                f"Table {source['table_number']}"
            )

    # Download analytical results
    st.download_button(
        label="Download comparison CSV",
        data=df.to_csv(index=False),
        file_name=f"{commodity}_comparison_FY25.csv",
        mime="text/csv",
        key=f"download_{response_id}"
    )

    st.caption(
        f"⚡ Structured analytics • "
        f"{result['total_time'] * 1000:.1f} ms • "
        f"No LLM tokens used"
    )

def display_assistant_response(result):
    """Render responses according to their content type."""

    if result.get("response_type") == "analytics":

        display_analytics_response(result)

    else:

        st.markdown(result["answer"])

        display_sources(result["sources"])

        display_performance(result)