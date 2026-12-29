"""Automatic visualisations for MineSight analytical responses."""

from decimal import Decimal, InvalidOperation

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


COMPANY_COLOURS = {
    "BHP": "#F6A54C",
    "Rio Tinto": "#4AC7C1",
    "Fortescue": "#AB92FC"
}

POSITIVE_COLOUR = "#22C55E"
NEGATIVE_COLOUR = "#EF4444"
NEUTRAL_COLOUR = "#94A3B8"
REMAINDER_COLOUR = "#334155"


def get_company_colour(company):
    """Return the dashboard colour for a company."""

    return COMPANY_COLOURS.get(
        company,
        NEUTRAL_COLOUR
    )


def format_number(value):
    """Format numerical values without unnecessary decimals."""

    return f"{value:,.3f}".rstrip("0").rstrip(".")


def get_metric(result, records):
    """Identify the analytical metric."""

    if result.get("metric"):
        return result["metric"]

    plan = result.get("query_plan") or {}

    metrics = plan.get("metrics") or []

    if len(metrics) == 1:
        return metrics[0]

    if records:
        return records[0].get("metric")

    return None


def get_commodity(result, records):
    """Identify the commodity being analysed."""

    if result.get("commodity"):
        return result["commodity"]

    plan = result.get("query_plan") or {}

    commodities = plan.get("commodities") or []

    if len(commodities) == 1:
        return commodities[0]

    if records:
        return records[0].get("product", "Production")

    return "Production"


def prepare_chart_records(records):
    """Validate numerical observations before plotting."""

    prepared = []

    for record in records:

        if not isinstance(record, dict):
            return []

        if record.get("value") is None:
            continue

        try:
            value = Decimal(str(record["value"]))

        except (InvalidOperation, TypeError, ValueError):
            return []

        if not value.is_finite():
            return []

        row = record.copy()

        row["value"] = value

        row["chart_unit"] = (
            row.get("display_unit")
            or row.get("unit")
            or ""
        )

        if not row.get("company"):
            return []

        if not row.get("operation"):
            return []

        prepared.append(row)

    return prepared


def compatible_records(records):
    """Prevent charts combining incompatible observations."""

    if len(records) < 2:
        return False

    for field in ("product", "metric", "chart_unit"):

        values = {
            row.get(field)
            for row in records
            if row.get(field)
        }

        if len(values) > 1:
            return False

    if any(not row["chart_unit"] for row in records):
        return False

    if any(row.get("high") is not None for row in records):
        return False

    return True


def apply_chart_style(fig, title, height=350):
    """Apply the MineSight dark theme."""

    fig.update_layout(
        title={
            "text": title,
            "font": {
                "size": 19,
                "color": "#F6A54C"
            }
        },
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={
            "color": "#E2E8F0",
            "size": 13
        },
        height=height,
        margin={
            "l": 20,
            "r": 85,
            "t": 70,
            "b": 40
        },
        hoverlabel={
            "bgcolor": "#1E293B",
            "font_color": "#F8FAFC"
        },
        showlegend=False
    )

    return fig


def comparison_chart(records, commodity, metric):
    """Create a horizontal comparison or ranking chart."""

    is_growth = metric == "growth"

    companies = {
        row["company"]
        for row in records
    }

    labels = []
    values = []
    colours = []
    text_labels = []
    hover_data = []

    unit = "%" if is_growth else records[0]["chart_unit"]

    for row in records:

        company = row["company"]
        operation = row["operation"]
        value = row["value"]

        if operation == "Group":
            label = company

        elif len(companies) == 1:
            label = operation

        else:
            label = f"{company} · {operation}"

        labels.append(label)
        values.append(float(value))

        if is_growth:

            colour = (
                POSITIVE_COLOUR
                if value > 0
                else NEGATIVE_COLOUR
                if value < 0
                else NEUTRAL_COLOUR
            )

            sign = "+" if value > 0 else ""

            text_labels.append(
                f"{sign}{format_number(value)}%"
            )

        else:

            colour = get_company_colour(company)

            text_labels.append(
                f"{format_number(value)} {unit}"
            )

        colours.append(colour)

        hover_data.append([
            company,
            operation,
            str(row.get("period", "—")),
            str(row.get("ending", "—")),
            str(row.get("basis", "—")),
            str(row.get("page", "—"))
        ])

    # Avoid merging observations with duplicate labels.
    if len(set(labels)) != len(labels):
        return None

    metric_title = metric.replace("_", " ").title()

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker={
                "color": colours
            },
            text=text_labels,
            textposition="outside",
            cliponaxis=False,
            customdata=hover_data,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Operation: %{customdata[1]}<br>"
                "Period: %{customdata[2]}<br>"
                "Period end: %{customdata[3]}<br>"
                "Basis: %{customdata[4]}<br>"
                "Value: %{text}<br>"
                "Source: Page %{customdata[5]}"
                "<extra></extra>"
            )
        )
    )

    fig.update_yaxes(
        autorange="reversed",
        automargin=True,
        showgrid=False
    )

    minimum = min(0, min(values))
    maximum = max(0, max(values))

    span = maximum - minimum or 1

    fig.update_xaxes(
        title="Growth (%)" if is_growth else unit,
        range=[
            minimum - span * 0.18 if minimum < 0 else 0,
            maximum + span * 0.20
        ],
        gridcolor="#273449",
        zeroline=True,
        zerolinecolor="#64748B",
        zerolinewidth=1.5
    )

    fig.update_layout(
        bargap=0.35
    )

    return apply_chart_style(
        fig,
        title=f"{commodity} · {metric_title}",
        height=max(300, 75 * len(records) + 110)
    )


def contribution_chart(records, commodity):
    """Display an operation's contribution to company production."""

    if len(records) != 2:
        return None

    operation, group = records

    if group["operation"] != "Group":
        return None

    if operation["operation"] == "Group":
        return None

    for field in (
        "company",
        "product",
        "period",
        "ending",
        "chart_unit",
        "basis"
    ):

        if operation.get(field) != group.get(field):
            return None

    operation_value = operation["value"]
    total_value = group["value"]

    if total_value <= 0:
        return None

    if operation_value < 0 or operation_value > total_value:
        return None

    remainder = total_value - operation_value

    percentage = operation_value / total_value * 100

    company = operation["company"]
    operation_name = operation["operation"]
    unit = operation["chart_unit"]

    fig = go.Figure()

    fig.add_trace(
        go.Pie(
            labels=[
                operation_name,
                "Remaining production"
            ],
            values=[
                float(operation_value),
                float(remainder)
            ],
            hole=0.70,
            sort=False,
            direction="clockwise",
            marker={
                "colors": [
                    get_company_colour(company),
                    REMAINDER_COLOUR
                ],
                "line": {
                    "color": "#0B1220",
                    "width": 2
                }
            },
            textinfo="label+percent",
            textposition="outside",
            automargin=True,
            hovertemplate=(
                "<b>%{label}</b><br>"
                "Production: %{value:,.2f} " + unit + "<br>"
                "Contribution: %{percent:.2%}"
                "<extra></extra>"
            )
        )
    )

    fig.add_annotation(
        text=(
            f"<b>{percentage:.2f}%</b>"
            f"<br>{operation_name}"
        ),
        x=0.5,
        y=0.5,
        showarrow=False,
        font={
            "size": 19,
            "color": "#F8FAFC"
        }
    )

    return apply_chart_style(
        fig,
        title=f"{company} · {commodity} contribution",
        height=390
    )


def build_analytical_chart(result):
    """Automatically select a chart for an analytical result."""

    records = prepare_chart_records(
        result.get("records") or []
    )

    if not compatible_records(records):
        return None

    metric = get_metric(result, records)

    commodity = get_commodity(result, records)

    calculation = result.get("calculation")

    if calculation == "contribution":

        if metric != "production":
            return None

        return contribution_chart(
            records,
            commodity
        )

    supported_metrics = {
        "production",
        "growth",
        "shipments",
        "ore_mined",
        "ore_processed"
    }

    if metric not in supported_metrics:
        return None

    return comparison_chart(
        records,
        commodity,
        metric
    )


def display_analytical_chart(result):
    """Render analytical charts and downloadable observations."""

    if result.get("engine") not in {
        "intelligent_router",
        "analytical_calculation",
        "sqlite"
    }:
        return

    if result.get("route") in {
        "clarification",
        "unsupported",
        "rag",
        "fallback"
    }:
        return

    if not result.get("records"):
        return

    response_id = result.get("response_id")

    if not response_id:
        return

    fig = build_analytical_chart(result)

    if fig is None:
        return

    st.plotly_chart(
        fig,
        use_container_width=True,
        theme=None,
        key=f"analytical_chart_{response_id}"
    )

    st.caption(
        "Only available observations are plotted. "
        "Missing values are excluded. "
        "Refer to the reporting dates and ownership bases above."
    )

    df = pd.DataFrame(result["records"])

    export_columns = [
        "rank",
        "company",
        "operation",
        "product",
        "metric",
        "period",
        "ending",
        "basis",
        "value",
        "display_unit",
        "page",
        "filename"
    ]

    if "display_unit" not in df.columns:
        export_columns.append("unit")

    available_columns = [
        column
        for column in export_columns
        if column in df.columns
    ]

    export_df = df[available_columns]

    st.download_button(
        label="Download analytical data CSV",
        data=export_df.to_csv(index=False),
        file_name="minesight_analysis.csv",
        mime="text/csv",
        key=f"analytical_download_{response_id}"
    )