import json
import pandas as pd
from pathlib import Path
from src.table_extractor import extract_tables


def clean_table(table_data):
    """Remove completely empty rows and columns from a table."""

    # Convert nested lists into a DataFrame
    df = pd.DataFrame(table_data)

    # Replace empty strings and whitespace with missing values
    df = df.replace(r"^\s*$", pd.NA, regex=True)

    # Remove completely empty columns
    df = df.dropna(axis=1, how="all")

    # Remove completely empty rows
    df = df.dropna(axis=0, how="all")

    # Reset row and column indexes
    df = df.reset_index(drop=True)
    df.columns = range(df.shape[1])

    return df

def reconstruct_headers(df):
    """Combine two-level table headers into descriptive column names."""

    df = df.copy()

    # Extract the first two header rows
    primary_headers = df.iloc[0].ffill()
    secondary_headers = df.iloc[1]

    new_headers = []

    for primary, secondary in zip(primary_headers, secondary_headers):

        if pd.isna(secondary):
            header = str(primary).strip()

        elif pd.isna(primary):
            header = str(secondary).strip()

        else:
            header = f"{primary} - {secondary}"

        new_headers.append(header)

    # Remove original header rows
    df = df.iloc[2:].copy()

    # Assign reconstructed column names
    df.columns = new_headers

    # Reset row index
    df = df.reset_index(drop=True)

    return df

def serialise_table(df, table_metadata, company):
    """Convert table rows into searchable text with metadata."""

    records = []

    for index, row in df.iterrows():

        text_parts = [f"Company: {company}"]

        for column, value in row.items():

            if pd.notna(value):
                text_parts.append(f"{column}: {value}")

        text = ". ".join(text_parts) + "."

        record = {
            "filename": table_metadata["filename"],
            "company": company,
            "page_number": table_metadata["page_number"],
            "table_number": table_metadata["table_number"],
            "row_number": index + 1,
            "content_type": "table",
            "text": text
        }

        records.append(record)

    return records

def save_records(records, output_path):
    """Save processed records to a JSON file."""

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            records,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(f"Saved {len(records)} records to {output_path}")


if __name__ == "__main__":

    pdf_path = Path("data/raw/bhp_2025.pdf")

    tables = extract_tables(pdf_path, strategy="text")

    first_table = tables[0]

    cleaned_table = clean_table(first_table["data"])

    processed_table = reconstruct_headers(cleaned_table)

    records = serialise_table(
        processed_table,
        first_table,
        company="BHP"
    )

    print("--- First Serialised Record ---")
    print(json.dumps(records[0], indent=4, ensure_ascii=False))

    print("\n--- Total Records ---")
    print(len(records))

    output_path = Path("data/processed/bhp_2025_tables.json")

    save_records(records, output_path)