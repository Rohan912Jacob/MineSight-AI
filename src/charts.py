import plotly.express as px
import plotly.graph_objects as go

def apply_chart_theme(fig):
    """Apply consistent MineSight AI chart styling."""

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",

        font=dict(
            family="Arial",
            size=13,
            color="#E2E8F0"
        ),

        title_font=dict(
            size=20,
            color="#F59E42"
        ),

        margin=dict(
            l=40,
            r=40,
            t=70,
            b=60
        ),

        height=420,

        hoverlabel=dict(
            bgcolor="#151E30",
            font_size=14
        )
    )

    fig.update_xaxes(
        gridcolor="#253047",
        zerolinecolor="#64748B"
    )

    fig.update_yaxes(
        gridcolor="#253047",
        zerolinecolor="#64748B"
    )

    return fig

def production_chart(df):
    """Create an interactive production comparison chart."""

    df = df.copy()

    df = df.sort_values(
        "fy25_production",
        ascending=True
    )

    unit = df["unit"].iloc[0]

    commodity = df["commodity"].iloc[0]

    fig = px.bar(
        df,
        x="fy25_production",
        y="operation",
        orientation="h",

        title=f"FY25 {commodity} Production",

        labels={
            "operation": "Operation",
            "fy25_production": f"Production ({unit})"
        },

        text="fy25_production",

        color_discrete_sequence=["#F59E42"]
    )

    fig.update_traces(
        texttemplate="%{x:,.1f}",
        textposition="outside",
        cliponaxis=False,

        hovertemplate=(
            "<b>%{y}</b><br>"
            "Production: %{x:,.1f} "
            + unit
            + "<extra></extra>"
        )
    )

    fig.update_xaxes(
        range=[0, df["fy25_production"].max() * 1.25]
    )

    return apply_chart_theme(fig)

def growth_chart(df):
    """Visualise year-on-year production changes."""

    df = df.copy()

    df = df.dropna(subset=["yoy_change"])

    df = df.sort_values(
        "yoy_change",
        ascending=False
    )

    colours = [
        "#22C55E" if value >= 0 else "#EF4444"
        for value in df["yoy_change"]
    ]

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=df["operation"],
            y=df["yoy_change"],

            marker_color=colours,

            text=[
                f"{value:+.1f}%"
                for value in df["yoy_change"]
            ],

            textposition="outside",

            hovertemplate=(
                "<b>%{x}</b><br>"
                "YoY Change: %{y:+.1f}%"
                "<extra></extra>"
            )
        )
    )

    fig.update_layout(
        title="Production Growth — FY25 vs FY24",
        xaxis_title="Operation",
        yaxis_title="Year-on-Year Change (%)",
        showlegend=False
    )

    fig.add_hline(
        y=0,
        line_color="#94A3B8",
        line_width=1
    )

    return apply_chart_theme(fig)

def production_growth_scatter(df):
    """Compare production volumes with annual growth."""

    df = df.copy()

    df = df.dropna(subset=["yoy_change"])

    unit = df["unit"].iloc[0]

    fig = px.scatter(
        df,

        x="fy25_production",
        y="yoy_change",

        text="operation",

        color="yoy_change",

        color_continuous_scale=[
            "#EF4444",
            "#94A3B8",
            "#22C55E"
        ],

        color_continuous_midpoint=0,

        title="Production vs Growth",

        labels={
            "fy25_production": f"Production ({unit})",
            "yoy_change": "YoY Change (%)"
        }
    )

    positions = [
        "top center" if growth >= 0
        else "bottom center"
        for growth in df["yoy_change"]
    ]

    fig.update_traces(
        marker=dict(
            size=17,
            line=dict(
                width=1,
                color="#E2E8F0"
            )
        ),

        textposition=positions,

        textfont=dict(
            size=12,
            color="#E2E8F0"
        ),

        cliponaxis=False,

        hovertemplate=(
            "<b>%{text}</b><br>"
            "Production: %{x:,.1f} "
            + unit
            + "<br>"
            "YoY Change: %{y:+.1f}%"
            "<extra></extra>"
        )
    )

    max_growth = max(
        abs(df["yoy_change"].min()),
        abs(df["yoy_change"].max()),
        1
    )

    fig.update_yaxes(
        range=[-max_growth * 1.4, max_growth * 1.4]
    )

    fig.add_hline(
        y=0,
        line_dash="dash",
        line_color="#64748B"
    )

    fig.update_layout(
        coloraxis_showscale=False
    )

    return apply_chart_theme(fig)