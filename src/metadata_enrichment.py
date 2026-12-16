from pathlib import Path
import json

from src.embeddings import load_records


COMMODITY_MAPPING = {
    "copper (kt)": "Copper",
    "escondida": "Copper",
    "pampa norte": "Copper",
    "copper south australia": "Copper",
    "antamina": "Copper",
    "carajás": "Copper",
    "iron ore (mt)": "Iron ore",
    "waio": "Iron ore",
    "samarco": "Iron ore",
    "steelmaking coal": "Steelmaking coal",
    "bma": "Steelmaking coal",
    "energy coal": "Energy coal",
    "nickel": "Nickel"
}


def identify_commodity(production_name):
    """Identify the commodity for a BHP production row."""

    production_name = production_name.lower()

    for keyword, commodity in COMMODITY_MAPPING.items():

        if keyword in production_name:
            return commodity

    return "Unknown"


def identify_unit(production_name):
    """Identify the production measurement unit."""

    name = production_name.lower()

    if "(kt)" in name:
        return "Kilotonnes"

    if "(mt)" in name:
        return "Million tonnes"

    return "Unknown"

def enrich_table_records(records):
    """Add commodity and measurement context to table records."""

    enriched_records = []

    for record in records:

        enriched = record.copy()

        text = record["text"]

        production_name = (
            text.split("Production: ", 1)[1]
            .split(". Quarter performance", 1)[0]
            .strip()
        )

        commodity = identify_commodity(production_name)

        unit = identify_unit(production_name)

        enriched["commodity"] = commodity
        enriched["unit"] = unit

        enriched["original_text"] = text

        enriched["text"] = (
            f"Commodity: {commodity}. "
            f"Unit: {unit}. "
            f"{text}"
        )

        enriched_records.append(enriched)

    return enriched_records

if __name__ == "__main__":

    input_path = Path(
        "data/processed/bhp_2025_tables.json"
    )

    output_path = Path(
        "data/processed/enriched_tables.json"
    )

    records = load_records(input_path)

    enriched_records = enrich_table_records(records)

    print("\n--- Metadata Enrichment Summary ---")

    for record in enriched_records:

        print(
            f"Row: {record['row_number']:2} | "
            f"Commodity: {record['commodity']:<20} | "
            f"Unit: {record['unit']}"
        )

    print("\n--- Sample Enriched Record ---")

    print(
        json.dumps(
            enriched_records[4],
            indent=4,
            ensure_ascii=False
        )
    )

    with open(output_path, "w", encoding="utf-8") as file:

        json.dump(
            enriched_records,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(f"\nSaved {len(enriched_records)} enriched records.")