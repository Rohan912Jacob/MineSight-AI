"""MineSight production analytics with source-linked figures and CSV export."""

import sqlite3
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from src.analytics_data import VIEWS, load_facts, observations, fmt

WIDTH = (
    {"width": "stretch"}
    if tuple(int(x) for x in st.__version__.split(".")[:2]) >= (1, 52)
    else {"use_container_width": True}
)
COLOURS = {"BHP": "#F6A54C", "Rio Tinto": "#4AC7C1", "Fortescue": "#AB92FC"}


def describe(r):
    if r["high"] is not None:
        return f"{fmt(r['value'])}–{fmt(r['high'])} {r['display_unit']}"
    if r["display_unit"] == "%":
        return f"{r['value']:+g}%"
    return fmt(r["value"]) + " " + r["display_unit"]


def chart(rows, view):
    fig = go.Figure()
    unit = rows[0]["display_unit"]
    labels = []
    for r in rows:
        label = r["company"] + " · " + r["operation"]
        if r["basis"] == "100%":
            label += " (100%)"
        elif r["company"] == "Fortescue":
            label += " (" + r["basis"] + ")"
        labels.append(label)
        colour = COLOURS[r["company"]]
        value = float(r["value"])
        hover = (
            r["product"]
            + " · "
            + r["metric"]
            + "<br>"
            + r["period"]
            + " · "
            + r["ending"]
            + "<br>"
            + r["basis"]
            + " · "
            + r["source"]
            + "<br><b>"
            + describe(r)
            + "</b><extra></extra>"
        )
        if r["high"] is None:
            if unit == "%":
                colour = "#45CA98" if value >= 0 else "#F67572"
            fig.add_bar(
                x=[value],
                y=[label],
                orientation="h",
                marker_color=colour,
                width=0.5,
                text=[describe(r)],
                textposition="outside",
                cliponaxis=False,
                hovertemplate=hover,
            )
        else:
            high = float(r["high"])
            fig.add_trace(
                go.Scatter(
                    x=[value, high],
                    y=[label, label],
                    mode="lines+markers",
                    line=dict(width=9, color=colour),
                    marker=dict(size=11, color=colour),
                    hovertemplate=hover,
                )
            )
            if r["actual"] is not None:
                fig.add_scatter(
                    x=[float(r["actual"])],
                    y=[label],
                    mode="markers",
                    marker=dict(
                        symbol="diamond",
                        size=14,
                        color="#E4EBF6",
                        line=dict(color="#162138", width=2),
                    ),
                    hovertemplate=f"Actual {fmt(r['actual'])} {unit} · {r['status']} range<extra></extra>",
                )
    nums = [
        float(r[k])
        for r in rows
        for k in ("value", "high", "actual")
        if r[k] is not None
    ]
    lo, hi = min(nums), max(nums)
    if rows[0]["high"] is None:
        lo = min(0, lo)
        hi = max(0, hi)
    margin = (hi - lo or 1) * 0.21
    fig.update_xaxes(
        title=unit if unit != "%" else "Year-on-year change (%)",
        range=[lo - margin if lo != 0 else 0, hi + margin],
        gridcolor="rgba(135,152,176,.20)",
        zeroline=True,
        zerolinecolor="#8090AA",
    )
    fig.update_yaxes(categoryorder="array", categoryarray=labels[::-1], automargin=True)
    fig.update_layout(
        height=max(230, len(rows) * 58 + 100),
        showlegend=False,
        margin=dict(l=5, r=22, t=15, b=45),
        barmode="overlay",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def export_frame(rows):
    items = []
    for r in rows:
        line = {
            "Company": r["company"],
            "Commodity": r["product"],
            "Operation": r["operation"],
            "Basis": r["basis"],
            "Period": r["period"],
            "Period end": r["ending"],
            "Metric": r["metric"],
            "Unit": r["display_unit"],
        }
        if r["high"] is None:
            line["Value"] = float(r["value"])
        else:
            line.update(Low=float(r["value"]), High=float(r["high"]))
            if r["actual"] is not None:
                line.update(Actual=float(r["actual"]), Position=r["status"])
        line["Mass basis"] = "Wet" if r["company"] == "Fortescue" else "As reported"
        line.update(Source=r["source"], Report=r["filename"])
        items.append(line)
    return pd.DataFrame(items)


def render_dashboard(metadata=None):
    st.header("Production analytics")
    st.caption(
        "2025 reports · Check the period end and ownership basis for each figure."
    )
    try:
        facts, warnings = load_facts(metadata=metadata)
    except (OSError, ValueError, sqlite3.Error) as exc:
        st.error(str(exc))
        st.code("python -m src.production_store", language="powershell")
        return
    titles = {
        "BHP": "FY2025 Operational Review",
        "Rio Tinto": "Q4 2025 Operations Review",
        "Fortescue": "June 2025 Quarterly Production Report",
    }
    for company in sorted({r["company"] for r in facts}):
        st.sidebar.write(company + " · " + titles.get(company, ""))
    for warning in warnings:
        st.warning(warning)

    c1, c2, c3 = st.columns([1.3, 1.2, 0.65])
    view = c1.selectbox(
        "View",
        [
            v
            for v in VIEWS
            if "ore " not in v or any(r["company"] == "Fortescue" for r in facts)
        ],
        key="ms_view",
    )
    options = observations(facts, view)
    if not options:
        st.info("No matching facts in this snapshot.")
        return
    products = sorted(
        {r["product"] for r in options},
        key=lambda p: (p != "Copper", p != "Iron ore", p),
    )
    product = c2.selectbox("Commodity", products, key="ms_product_" + view)
    is_growth = view == "Annual growth"
    unit = c3.selectbox(
        "Unit",
        ["%"] if is_growth else ["kt", "Mt"],
        index=int(
            not is_growth
            and product in ("Iron ore", "Steelmaking coal", "Energy coal", "Bauxite")
        ),
        disabled=is_growth,
        key="ms_unit_" + view + product,
    )
    pool = [r for r in observations(facts, view, unit) if r["product"] == product]
    companies = sorted({r["company"] for r in pool})
    scope_options = ["All rows"]
    if any(r["operation"] == "Group" for r in pool) and any(
        r["operation"] != "Group" for r in pool
    ):
        scope_options = ["Company totals", "Operations", "All rows"]
    if (
        product == "Iron ore"
        and "shipments" not in view
        and len(companies) > 1
        and any(r["basis"] == "100%" for r in pool)
    ):
        scope_options.insert(0, "100% operations")
    if "Fortescue" in companies:
        scope_options = (
            ["All rows", "100% basis", "Fortescue share"]
            if "shipments" in view
            else ["All rows"]
        )
    key = view + "_" + product
    a, b = st.columns([1.5, 1])
    chosen = a.multiselect(
        "Companies", companies, default=companies, key="ms_cos_" + key
    )
    scope = b.radio("Coverage", scope_options, horizontal=True, key="ms_scope_" + key)
    pool = [
        r
        for r in pool
        if r["company"] in chosen
        and (
            scope == "All rows"
            or (scope == "100% basis" and r["basis"] == "100%")
            or (scope == "Fortescue share" and r["basis"] == scope)
            or (
                scope == "100% operations"
                and r["basis"] == "100%"
                and r["operation"] != "Group"
            )
            or (scope == "Company totals" and r["operation"] == "Group")
            or (scope == "Operations" and r["operation"] != "Group")
        )
    ]
    if not pool:
        st.info(
            "Select a company with matching data or choose another coverage option."
        )
        return
    if any(r["operation"] != "Group" for r in pool):
        labels = sorted({r["label"] for r in pool})
        selected = st.multiselect(
            "Operations and reporting basis",
            labels,
            default=labels,
            key="ms_ops_" + key + scope + str(chosen),
        )
        pool = [r for r in pool if r["label"] in selected]
        if not pool:
            st.info("Select at least one operation.")
            return
    pool.sort(key=lambda r: r["value"], reverse=True)
    if any(r["company"] == "Fortescue" for r in pool):
        st.caption(
            "Fortescue reports wet metric tonnes. Its share overlaps the 100% total. Rio Tinto shipments cover Pilbara only."
        )
    if len({r["ending"] for r in pool}) > 1:
        st.caption(
            "The periods end six months apart. Compare the reporting dates and ownership bases before interpreting differences."
        )
    if product == "Iron ore" or scope == "All rows":
        st.caption(
            "Group totals can overlap operations. The same mine may appear on two bases. Rows are never added together."
        )
    if len(pool) <= 3:
        for col, r in zip(st.columns(len(pool)), pool):
            with col.container(border=True):
                st.markdown(f"**{r['company']} · {r['operation']}**")
                st.metric(r["period"] + " · " + r["basis"], describe(r))
                if r["actual"] is not None:
                    st.write(
                        f"Actual **{fmt(r['actual'])} {unit}** · {r['status']} range"
                    )
                st.caption(f"Period end · {r['ending']} · {r['source']}")
    else:
        cols = st.columns(3)
        cols[0].metric("Selected rows", len(pool))
        cols[1].metric(
            "Highest lower bound" if pool[0]["high"] is not None else "Highest value",
            describe(pool[0]),
        )
        cols[1].caption(pool[0]["label"])
        cols[2].metric("Reporting bases", len({r["basis"] for r in pool}))
    if len(pool) == 2 and len({r["company"] for r in pool}) == 2 and unit == "%":
        gap = pool[0]["value"] - pool[1]["value"]
        st.caption(
            f"Difference between annual growth rates · {fmt(gap)} percentage points. Each company uses its own prior year."
        )
    st.subheader(product + " · " + view.lower())
    if pool[0]["high"] is not None:
        st.caption(
            "Coloured lines span the guidance ranges."
            + (
                " Diamonds show reported actuals."
                if pool[0]["actual"] is not None
                else ""
            )
        )
    if product == "Alumina" and view == "2026 guidance":
        st.caption(
            "Rio Tinto includes Queensland Alumina Limited at 100% in its 2026 guidance. Additional QAL output was excluded in 2025."
        )
    st.plotly_chart(chart(pool, view), **WIDTH, config={"displaylogo": False})
    df = export_frame(pool)
    c1, c2 = st.columns([3, 1])
    c1.subheader("Selected figures")
    c2.download_button(
        "Download CSV",
        df.to_csv(index=False).encode("utf-8-sig"),
        file_name="MineSight_"
        + product.replace(" ", "_")
        + "_"
        + view.replace(" ", "_")
        + ".csv",
        mime="text/csv",
        **WIDTH,
    )
    st.dataframe(df.drop(columns=["Report"]), hide_index=True, **WIDTH)
    with st.expander("Check source passages"):
        for r in pool:
            st.markdown(f"**{r['label']}** · {r['source']} · {r['origin']}")
            st.caption(r["filename"])
            st.text(r["detail"])
