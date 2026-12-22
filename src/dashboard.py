import streamlit as st

from pathlib import Path

from src.embeddings import load_records

from src.numerical_processor import (
    build_production_dataframe
)

from src.charts import (
    production_chart,
    growth_chart,
    production_growth_scatter
)

@st.cache_data
def load_dashboard_data():

    records = load_records(
        Path("data/processed/enriched_tables.json")
    )

    df = build_production_dataframe(records)

    return df

def render_dashboard():

    st.header("Production Analytics")

    st.caption(
        "Explore operational performance from "
        "BHP's FY2025 Operational Review."
    )

    df = load_dashboard_data()

    # Remove commodity totals and alternative
    # reporting bases from operation comparisons
    excluded_rows = [
        "Copper",
        "Iron ore",
        "WAIO (100% basis)",
        "BMA (100% basis)"
    ]

    operations_df = df[
        ~df["operation"].isin(excluded_rows)
    ].copy()

    # Commodity selection
    commodity = st.selectbox(
        "Select commodity",
        operations_df["commodity"].unique()
    )

    filtered_df = operations_df[
        operations_df["commodity"] == commodity
    ]

    # Operation selection
    selected_operations = st.multiselect(
        "Select operations",
        options=filtered_df["operation"].tolist(),
        default=filtered_df["operation"].tolist()
    )

    filtered_df = filtered_df[
        filtered_df["operation"].isin(selected_operations)
    ]

    if filtered_df.empty:

        st.warning("Select at least one operation.")
        return

    st.divider()

    # KPI calculations
    highest_producer = filtered_df.loc[
        filtered_df["fy25_production"].idxmax()
    ]

    highest_growth = filtered_df.loc[
        filtered_df["yoy_change"].idxmax()
    ]

    col1, col2, col3 = st.columns(3)

    with col1:

        st.metric(
            "Selected operations",
            len(filtered_df)
        )

    with col2:

        st.metric(
            "Highest reported production",
            f"{highest_producer['fy25_production']:,.1f} "
            f"{highest_producer['unit']}"
        )

        st.caption(highest_producer["operation"])

    with col3:

        st.metric(
            "Highest YoY change",
            f"{highest_growth['yoy_change']:+.1f}%"
        )

        st.caption(highest_growth["operation"])

    st.divider()

        # Interactive chart tabs
    tab1, tab2, tab3 = st.tabs([
        "Production Volume",
        "Year-on-Year Growth",
        "Production vs Growth"
    ])

    with tab1:

        st.plotly_chart(
            production_chart(filtered_df),
            use_container_width=True,
            theme=None
        )

    with tab2:

        st.plotly_chart(
            growth_chart(filtered_df),
            use_container_width=True,
            theme=None
        )

    with tab3:

        if len(filtered_df) > 1:

            st.plotly_chart(
                production_growth_scatter(filtered_df),
                use_container_width=True,
                theme=None
            )

        else:

            st.info(
                "Select at least two operations "
                "to compare production and growth."
            )

    # Underlying data
    st.subheader("Underlying production data")

    display_df = filtered_df[
        [
            "operation",
            "commodity",
            "unit",
            "fy25_production",
            "yoy_change"
        ]
    ].copy()

    display_df = display_df.rename(
        columns={
            "operation": "Mining Operation",
            "commodity": "Commodity",
            "unit": "Unit",
            "fy25_production": "FY25 Production",
            "yoy_change": "YoY Change"
        }
    )

    display_df = display_df.sort_values(
        "FY25 Production",
        ascending=False
    )

    styled_df = display_df.style.format({
        "FY25 Production": "{:,.1f}",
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

    st.caption(
        "Source: BHP Operational Review FY2025, page 1. "
        "Figures use the reporting basis specified by BHP. "
        "Ownership and consolidation bases may differ."
    )

    # Download data
    csv = filtered_df.to_csv(index=False)

    st.download_button(
        label="Download production data",
        data=csv,
        file_name=f"{commodity}_production_fy25.csv",
        mime="text/csv"
    )