import streamlit as st
import pandas as pd
from src.analytical_charts import display_analytical_chart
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

            score = source.get("score")

            retrieval_label = (
                f"Similarity: {score:.4f}"
                if score is not None
                else "Exact evidence match"
            )

            st.caption(
                f"Page {source['page_number']}  •  "
                f"{source['content_type'].title()}  •  "
                f"{retrieval_label}"
            )

            st.text(source["text"])

            if index < len(sources):
                st.divider()

def format_duration(seconds):
    """Format execution time in appropriate units."""

    if seconds is None:
        return "Unavailable"

    if seconds < 1:
        return f"{seconds * 1000:.1f} ms"

    return f"{seconds:.2f} s"


def identify_execution_type(result):
    """Identify how the assistant generated its answer."""

    engine = result.get("engine", "")
    route = result.get("route", "")
    finish_reason = result.get("finish_reason", "")

    if route == "clarification":
        return "clarification"

    if route == "unsupported":
        return "unsupported"

    if engine == "intelligent_router":
        return "intelligent"

    if engine == "analytical_calculation":
        return "calculation"

    if engine == "sqlite":
        return "database"

    if engine == "clarification":
        return "clarification"

    if finish_reason == "metadata_lookup":
        return "direct"

    return "rag"


def display_performance(result):
    """Display route-specific performance information."""
    if result.get("engine") == "evidence_extract":

        duration = format_duration(
            result.get("total_time", 0)
        )

        if result.get("route") == "unsupported":

            st.caption(
                f"⚠️ Evidence unavailable · {duration}"
            )

        else:

            st.caption(
                f"📖 Extracted report evidence · "
                f"{duration} · No generation tokens used"
            )

        return

    execution_type = identify_execution_type(result)

    total_time = result.get("total_time")

    duration = format_duration(total_time)

    sources = result.get("sources", [])

    # --------------------------------------------------
    # Clarification
    # --------------------------------------------------

    if execution_type == "clarification":

        st.caption(
            f"💬 Awaiting clarification · {duration}"
        )

        return

    # --------------------------------------------------
    # Unsupported requests
    # --------------------------------------------------

    if execution_type == "unsupported":

        st.caption(
            f"⚠️ Data unavailable · {duration}"
        )

        return

    # --------------------------------------------------
    # Direct knowledge base lookup
    # --------------------------------------------------

    if execution_type == "direct":

        st.caption(
            f"⚡ Direct knowledge base lookup · {duration}"
        )

        return

    # --------------------------------------------------
    # SQLite lookup
    # --------------------------------------------------

    if execution_type == "database":

        st.caption(
            f"🗄️ Structured data lookup · "
            f"{duration} · No LLM tokens used"
        )

        return

    # --------------------------------------------------
    # Deterministic calculation
    # --------------------------------------------------

    if execution_type == "calculation":

        calculation = result.get(
            "calculation",
            "calculation"
        )

        calculation_labels = {
            "contribution": "Percentage contribution",
            "difference": "Numerical difference",
            "ranking": "Operation ranking"
        }

        label = calculation_labels.get(
            calculation,
            "Calculation"
        )

        st.caption(
            f"🧮 Deterministic calculation · "
            f"{duration} · No LLM tokens used"
        )

        with st.expander("Execution details"):

            col1, col2 = st.columns(2)

            col1.metric(
                "Calculation type",
                label
            )

            col2.metric(
                "Execution time",
                duration
            )

            st.caption(
                "Calculated using structured production "
                "records and Python arithmetic."
            )

        return

    # --------------------------------------------------
    # Intelligent query router
    # --------------------------------------------------

    if execution_type == "intelligent":

        plan = result.get("query_plan", {})

        records = result.get("records", [])

        corrections = result.get("corrections", [])

        planning_time = result.get(
            "planning_time",
            0
        )

        companies = plan.get("companies", [])

        available_companies = {
            row["company"]
            for row in records
            if "company" in row
        }

        missing_companies = [
            company
            for company in companies
            if company not in available_companies
        ]

        st.caption(
            f"🧠 AI-assisted analytics · {duration}"
        )

        with st.expander("Execution details"):

            st.markdown("#### Query interpretation")

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Intent",
                str(
                    plan.get("intent", "Unknown")
                ).replace("_", " ").title()
            )

            col2.metric(
                "Companies requested",
                len(companies)
            )

            col3.metric(
                "Observations returned",
                len(records)
            )

            st.divider()

            st.markdown("#### Performance")

            col4, col5, col6 = st.columns(3)

            col4.metric(
                "Planning time",
                format_duration(planning_time)
            )

            col5.metric(
                "Total route time",
                duration
            )

            col6.metric(
                "Validation corrections",
                len(corrections)
            )

            st.divider()

            col7, col8 = st.columns(2)

            col7.metric(
                "Planner input tokens",
                result.get("input_tokens", 0)
            )

            col8.metric(
                "Planner output tokens",
                result.get("output_tokens", 0)
            )

            if missing_companies:

                st.info(
                    "No matching observations for "
                    + ", ".join(missing_companies)
                )

            st.divider()

            st.markdown("#### Execution method")

            st.write(
                "The local language model interpreted "
                "the question. Python validated the query "
                "and calculated the answer using "
                "structured production records."
            )

            st.markdown("#### Query plan")

            st.json(plan)

            if corrections:

                st.markdown(
                    "#### Validation corrections"
                )

                st.json(corrections)

        return

    # --------------------------------------------------
    # Retrieval-augmented generation
    # --------------------------------------------------

    st.caption(
        f"📚 Retrieval-augmented generation · "
        f"{duration} · {len(sources)} sources"
    )

    with st.expander(
        "Performance metrics",
        expanded=False
    ):

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Response time",
            duration
        )

        col2.metric(
            "Generation speed",
            f"{result.get('tokens_per_second', 0):.1f} t/s"
        )

        col3.metric(
            "Retrieved records",
            len(sources)
        )

        st.divider()

        col4, col5, col6 = st.columns(3)

        col4.metric(
            "Input tokens",
            result.get("input_tokens", 0)
        )

        col5.metric(
            "Output tokens",
            result.get("output_tokens", 0)
        )

        col6.metric(
            "Retrieval time",
            format_duration(
                result.get("retrieval_time")
            )
        )

        st.divider()

        st.caption(
            "The answer was generated using retrieved "
            "document passages and the local language model."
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

        # Automatic analytical visualisations
        display_analytical_chart(result)

        # Document evidence
        display_sources(
            result.get("sources", [])
        )

        # Execution transparency
        display_performance(result)