"""Direct answers from BHP's FY25 production table. No model call required."""
import re
from time import perf_counter

import pandas as pd

from src.numerical_processor import build_production_dataframe
from src.query_router import (
    COMPANY_ALIASES, identify_commodities, identify_query_type, normalise_query
)

# Explicitly select one reported row per commodity. Never sum overlapping bases.
SUMMARY_ROWS = {
    "Copper": "Copper",
    "Iron ore": "Iron ore",
    "Nickel": "Nickel – Western Australia Nickel",
    "Steelmaking coal": "Steelmaking coal – BMA",
    "Energy coal": "Energy coal – NSWEC",
}
SOURCE = "Source: BHP FY2025 Operational Review, page 1, table 1 (bhp_2025.pdf)."


def unsupported_companies(query):
    """This version supports a BHP-only index. Check every known alias."""
    q = normalise_query(query)
    return [
        name for name, aliases in COMPANY_ALIASES.items()
        if name != "BHP" and any(
            re.search(rf"\b{re.escape(alias)}\b", q) for alias in aliases
        )
    ]


def supported_period(query):
    q = normalise_query(query)
    excluded = (
        r"\b(guidance|forecasts?|expected|projected|estimates?|outlook|"
        r"targets?|quarter\w*|q[1-4]|h[12]|monthly|next|last|calendar|"
        r"costs?|prices?|sales|revenue|profit|reserves?|capex|why|explain)\b"
    )
    if re.search(excluded, q) or re.search(r"\b(?:fy\s*)?\d{2,4}e\b", q):
        return False
    years = re.findall(r"\bfy\s*(\d{2,4})\b|\b(20\d{2})\b", q)
    return all((fy or year) in {"25", "2025"} for fy, year in years)


def production_table(metadata):
    records = [
        r for r in metadata
        if r.get("filename") == "bhp_2025.pdf"
        and r.get("content_type") == "table"
        and r.get("page_number") == 1 and r.get("table_number") == 1
        and r.get("commodity") in SUMMARY_ROWS
    ]
    return build_production_dataframe(records).drop_duplicates()


def format_table(rows, label):
    lines = [
        f"| {label} | FY25 production | YoY change |",
        "|---|---:|---:|",
    ]
    for row in rows.itertuples():
        change = "—" if pd.isna(row.yoy_change) else f"{row.yoy_change:+g}%"
        lines.append(
            f"| {row.operation} | {row.fy25_production:,.1f} {row.unit} | {change} |"
        )
    return "\n".join(lines)


def individual_production_answer(query, metadata):
    """Match only explicit FY25 production questions."""
    q = normalise_query(query.replace("’", "'"))
    q = re.sub(r"\bfy\s*(?:20)?25\b", "fy25", q)
    if "fy25" not in q or not supported_period(query):
        return None

    df = production_table(metadata)
    if df.empty:
        return None

    matches = []
    for row in df.itertuples():
        commodity = row.commodity.lower()
        name = row.operation.split(" – ")[-1]
        subjects = [name]
        if row.operation == SUMMARY_ROWS[row.commodity]:
            subjects = ["BHP"]
            if name != row.commodity:
                subjects.append(name)

        for subject in subjects:
            s = normalise_query(subject)
            questions = {
                f"what was {s} {commodity} production in fy25",
                f"how much {commodity} did {s} produce in fy25",
                f"what was the {commodity} production at {s} in fy25",
                f"what was {commodity} production at {s} in fy25",
                f"what was bhp {commodity} production at {s} in fy25",
            }
            if q in questions:
                matches.append((subject, row))

    if len(matches) != 1:
        return None

    subject, row = matches[0]
    return (
        f"BHP reported **{row.fy25_production:,.1f} {row.unit}** "
        f"of {row.commodity.lower()} production"
        + ("" if subject == "BHP" else f" at **{subject}**")
        + f" in FY25.\n\n{SOURCE}"
    )


def commodity_answer(query, metadata):
    intent = identify_query_type(query)
    if intent not in {"commodity_availability", "cross_commodity"}:
        return None
    if not supported_period(query):
        return None

    names = identify_commodities(query)
    q = normalise_query(query)
    df = production_table(metadata)
    if df.empty:
        return "The BHP FY25 production table is unavailable in the current index."

    missing = [name for name in names if name not in set(df["commodity"])]
    if missing:
        return (
            f"No separate production row for **{', '.join(missing)}** appears "
            "in BHP's FY25 summary table. Other sections may mention it.\n\n" + SOURCE
        )

    selected = df[df["commodity"].isin(names)].copy()
    if selected.duplicated(["commodity", "operation"]).any():
        return "Conflicting production rows found. Please check the source table.\n\n" + SOURCE

    # Keep separately labelled 100% figures out of the default comparison.
    if re.search(r"\b100\s*(?:percent|basis)\b", q) or "100%" in query:
        return None
    selected = selected[~selected["operation"].str.contains("100% basis", regex=False)]
    summary = selected[selected["operation"] == selected["commodity"].map(SUMMARY_ROWS)]
    if len(summary) != len(names):
        return "A requested summary row could not be verified.\n\n" + SOURCE

    # Commodity totals aren't mine names. Single-operation rows include a prefix.
    ops = selected[selected["operation"] != selected["commodity"]].copy()
    ops["operation"] = ops["operation"].str.split(" – ", n=1).str[-1]

    if len(names) > 1:
        overlap = re.search(
            r"\b(both|common|same|shared|overlap|per mine|each mine|which mines?|"
            r"which operations?|what mines?|what operations?)\b", q
        )
        if overlap:
            counts = ops.groupby("operation")["commodity"].nunique()
            common = counts[counts == len(names)].index
            if common.empty:
                return (
                    "No operation is listed under all of **"
                    + ", ".join(names) + "** in BHP's FY25 production table. "
                    "The table alone cannot establish what else each mine produces."
                    "\n\n" + SOURCE
                )
            rows = ops[ops["operation"].isin(common)].copy()
            rows["operation"] += " — " + rows["commodity"]
            return format_table(rows, "Operation and commodity") + "\n\n" + SOURCE
        if not re.search(r"\b(production|output|produced|produce)\b", q) and intent == "cross_commodity":
            return None
        return (
            "### BHP FY25 reported production\n\n"
            + format_table(summary, "Reported row")
            + "\n\nUnits are shown per row. 1 Mt = 1,000 kt.\n\n" + SOURCE
        )

    row = summary.iloc[0]
    answer = (
        f"### BHP FY25 {names[0].lower()} production\n\n"
        f"**{row.operation}** — {row.fy25_production:,.1f} {row.unit}"
    )
    if names[0] in {"Copper", "Iron ore"} and not ops.empty:
        answer += "\n\n" + format_table(
            ops.sort_values("fy25_production", ascending=False), "Operation"
        )
    return answer + "\n\n" + SOURCE


def direct_lookup(query, metadata):
    """Return a standard pipeline result or None to continue to retrieval."""
    start = perf_counter()
    other = unsupported_companies(query)
    if other:
        answer = (
            "This version supports BHP's FY2025 report only. "
            f"I can't verify figures for **{', '.join(other)}**."
        )
    else:
        answer = individual_production_answer(query, metadata)
        if answer is None:
            answer = commodity_answer(query, metadata)
    if answer is None:
        return None
    elapsed = perf_counter() - start
    return {
        "question": query, "answer": answer, "sources": [],
        "retrieval_time": elapsed, "generation_time": 0, "total_time": elapsed,
        "input_tokens": 0, "output_tokens": 0, "tokens_per_second": 0,
        "finish_reason": "metadata_lookup",
    }


if __name__ == "__main__":
    import json
    from pathlib import Path

    records = json.loads(Path("data/processed/enriched_metadata.json").read_text(encoding="utf-8"))
    checks = [
        ("What was BHP's copper production in FY25?", ["2,016.7 kt"]),
        ("How much copper did Escondida produce in FY25?", ["1,304.9 kt"]),
        ("What was copper production at Antamina in FY25?", ["118.9 kt"]),
        ("What was BHP's iron ore production in FY25?", ["263.0 Mt"]),
        ("How much iron ore did WAIO produce in FY25?", ["256.6 Mt"]),
        ("What was BHP's nickel production in FY25?", ["30.2 kt"]),
        ("What was BHP's copper production in Q4 FY25?", None),
        ("What was BHP's copper production guidance for FY25?", None),
        ("How much copper did Unknown Mine produce in FY25?", None),
        ("Compare copper production at Escondida and Antamina in FY25.", None),
        ("Do you have information on iron ore?", ["263.0 Mt", "256.6 Mt", "6.4 Mt", "+34%"]),
        ("Do you have lithium data?", ["No separate production row"]),
        ("Compare iron ore and copper per mine that does both.", ["No operation"]),
        ("Compare copper and nickel production.", ["2,016.7 kt", "30.2 kt"]),
        ("Compare Rio Tinto and BHP copper production in FY25.", ["can't verify"]),
        ("Compare copper and nickel guidance for FY26.", None),
        ("Compare copper and nickel production in FY24.", None),
        ("How much is BHP spending on Jansen Stage 1?", None),
    ]
    for question, expected in checks:
        result = direct_lookup(question, records)
        if expected is None:
            assert result is None, question
        else:
            assert result and all(x in result["answer"] for x in expected), (question, result)
            if "iron ore?" in question:
                assert "290.0" not in result["answer"]
                print(result["answer"], "\n")
        print("PASS", question)
