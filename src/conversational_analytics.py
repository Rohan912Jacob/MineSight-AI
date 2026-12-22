import re
from time import perf_counter
from uuid import uuid4

from src.commodity_lookup import (
    unsupported_companies,
    supported_period
)

from src.query_router import identify_commodities

from src.query_decomposer import (
    identify_entities,
    extract_commodity,
    extract_period,
    is_comparison_query
)

from src.numerical_processor import build_production_dataframe

def is_analytics_query(query):
    """Identify supported production comparison questions."""
    
    # Prevent unsupported company comparisons
    if unsupported_companies(query):
        return False

    # Prevent unsupported reporting periods
    if not supported_period(query):
        return False

    # Route cross-commodity questions separately
    if len(identify_commodities(query)) > 1:
        return False

    entities = identify_entities(query)

    commodity = extract_commodity(query)

    period = extract_period(query)

    comparison = is_comparison_query(query)

    production_keywords = [
        "production",
        "produce",
        "produced",
        "output"
    ]

    production_query = any(
        re.search(rf"\b{word}\b", query, re.IGNORECASE)
        for word in production_keywords
    )

    unsupported_terms = re.search(
        r"\b(guidance|forecast|expected|projected|Q[1-4])\b",
        query,
        re.IGNORECASE
    )

    return (
        comparison
        and len(entities) >= 2
        and commodity is not None
        and period == "FY25"
        and production_query
        and not unsupported_terms
    )

def get_analytics_data(query, metadata):
    """Retrieve numerical records for requested operations."""

    entities = identify_entities(query)

    commodity = extract_commodity(query)

    table_records = [
        record
        for record in metadata
        if record["content_type"] == "table"
        and record["filename"] == "bhp_2025.pdf"
    ]

    df = build_production_dataframe(table_records)

    if df.empty or commodity is None:
        return None

    filtered_df = df[
        (df["commodity"].str.lower() == commodity.lower())
        &
        (df["operation"].isin(entities))
    ].copy()

    # Ensure all requested entities are available
    if len(filtered_df) != len(entities):
        return None

    # Prevent comparisons across incompatible units
    if filtered_df["unit"].nunique() != 1:
        return None

    return filtered_df.sort_values(
        "fy25_production",
        ascending=False
    )

def generate_analytics_response(query, metadata):
    """Generate a deterministic analytical response."""

    start_time = perf_counter()

    if not is_analytics_query(query):
        return None

    # Keep this route limited to the supported FY25 dataset
    periods = re.findall(
        r"\bFY\s?\d{2,4}\b",
        query,
        re.IGNORECASE
    )

    if len(periods) != 1:
        return None

    df = get_analytics_data(query, metadata)

    if df is None or df.empty:
        return None

    commodity = df["commodity"].iloc[0]

    unit = df["unit"].iloc[0]

    highest = df.loc[
        df["fy25_production"].idxmax()
    ]

    lowest = df.loc[
        df["fy25_production"].idxmin()
    ]

    summary = (
        f"**{highest['operation']}** recorded the highest "
        f"reported {commodity.lower()} production at "
        f"**{highest['fy25_production']:,.1f} {unit}**, "
        f"while **{lowest['operation']}** recorded "
        f"**{lowest['fy25_production']:,.1f} {unit}**."
    )

    elapsed = perf_counter() - start_time

    return {
        "response_type": "analytics",
        "response_id": str(uuid4()),
        "question": query,
        "answer": summary,
        "data": df.to_dict(orient="records"),
        "commodity": commodity,
        "unit": unit,
        "sources": [],
        "retrieval_time": elapsed,
        "generation_time": 0,
        "total_time": elapsed,
        "input_tokens": 0,
        "output_tokens": 0,
        "tokens_per_second": 0,
        "finish_reason": "structured_analytics"
    }

if __name__ == "__main__":

    from pathlib import Path
    from src.embeddings import load_records

    metadata = load_records(
        Path("data/processed/enriched_metadata.json")
    )

    test_queries = [

        "Compare copper production at Escondida "
        "and Antamina in FY25.",

        "Compare copper production at Escondida, "
        "Antamina and Pampa Norte in FY25.",

        "Compare iron ore production at WAIO "
        "and Samarco in FY25.",

        "How much is BHP spending on Jansen Stage 1?",

        "Compare copper production guidance at "
        "Escondida and Antamina in FY26."
    ]

    for query in test_queries:

        print("\n" + "=" * 70)

        print(f"Question: {query}")

        analytical = is_analytics_query(query)

        print(f"Analytics query: {analytical}")

        if analytical:

            df = get_analytics_data(query, metadata)

            if df is not None:

                print(
                    df[
                        [
                            "operation",
                            "fy25_production",
                            "unit",
                            "yoy_change"
                        ]
                    ].to_string(index=False)
                )

            else:
                print("Insufficient structured data.")