import re
import pandas as pd

from pathlib import Path
from src.embeddings import load_records


def extract_production_data(record):
    """Extract structured FY25 production metrics."""

    if record["content_type"] != "table":
        return None

    text = record["text"]

    # Extract operation name and unit
    operation_match = re.search(
        r"Production:\s*(.*?)\s*\((kt|Mt)\)",
        text
    )

    # Extract annual production
    production_match = re.search(
        r"Full year performance - FY25:\s*([\d,]+(?:\.\d+)?)",
        text
    )

    # Extract annual percentage change
    change_match = re.search(
        r"Full year performance - v FY24:\s*(\(?\d+(?:\.\d+)?%\)?)",
        text
    )

    if not operation_match or not production_match:
        return None

    operation = operation_match.group(1).strip()

    unit = operation_match.group(2)

    production = float(
        production_match.group(1).replace(",", "")
    )

    change = None

    if change_match:

        raw_change = change_match.group(1)

        change = float(
            raw_change.replace("%", "")
            .replace("(", "")
            .replace(")", "")
        )

        if "(" in raw_change:
            change = -change

    return {
        "operation": operation,
        "commodity": record.get("commodity"),
        "unit": unit,
        "fy25_production": production,
        "yoy_change": change,
        "filename": record["filename"],
        "page_number": record["page_number"],
        "table_number": record["table_number"]
    }

def build_production_dataframe(records):
    """Convert structured production records into a DataFrame."""

    production_data = []

    for record in records:

        extracted = extract_production_data(record)

        if extracted is not None:
            production_data.append(extracted)

    return pd.DataFrame(production_data)

if __name__ == "__main__":

    records = load_records(
        Path("data/processed/enriched_tables.json")
    )

    df = build_production_dataframe(records)

    print("\n--- Production Data ---")

    print(df.to_string(index=False))

    print("\n--- Data Types ---")

    print(df.dtypes)

    print("\n--- Total Records ---")

    print(len(df))

    print("\n--- Copper Comparison ---")

    selected_operations = [
        "Escondida",
        "Antamina",
        "Pampa Norte"
    ]

    comparison = df[
        df["operation"].isin(selected_operations)
    ]

    print(
        comparison[
            [
                "operation",
                "fy25_production",
                "unit",
                "yoy_change"
            ]
        ].to_string(index=False)
    )
    