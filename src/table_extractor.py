import pymupdf
from pathlib import Path


def extract_tables(pdf_path, strategy="lines"):
    """Detect and extract tables from a PDF."""

    extracted_tables = []

    with pymupdf.open(pdf_path) as document:

        for page in document:

            tables = page.find_tables(strategy=strategy)

            for index, table in enumerate(tables.tables):

                table_data = {
                    "filename": pdf_path.name,
                    "page_number": page.number + 1,
                    "table_number": index + 1,
                    "rows": table.row_count,
                    "columns": table.col_count,
                    "data": table.extract()
                }

                extracted_tables.append(table_data)

    return extracted_tables

def compare_strategies(pdf_path):
    """Compare different PDF table extraction strategies."""

    strategies = ["lines", "lines_strict", "text"]

    for strategy in strategies:

        print(f"\n--- Strategy: {strategy} ---")

        tables = extract_tables(pdf_path, strategy)

        results = analyse_table_quality(tables)

        total_cells = sum(
            result["total_cells"] for result in results
        )

        total_missing = sum(
            result["missing_cells"] for result in results
        )

        total_multiline = sum(
            result["multiline_cells"] for result in results
        )

        missing_percentage = (
            total_missing / total_cells * 100
            if total_cells else 0
        )

        print(f"Tables detected: {len(tables)}")
        print(f"Total cells: {total_cells}")
        print(f"Missing cells: {total_missing}")
        print(f"Missing percentage: {missing_percentage:.2f}%")
        print(f"Multiline cells: {total_multiline}")

        # Preview tables detected on page 1
        for table in tables:
            if table["page_number"] == 1:

                print(
                    f"\nPage 1 | Table {table['table_number']} | "
                    f"Rows: {table['rows']} | "
                    f"Columns: {table['columns']}"
                )

                for row in table["data"][:10]:
                    print(row)

def analyse_table_quality(tables):
    """Analyse missing cells and multiline cells in extracted tables."""

    results = []

    for table in tables:

        total_cells = 0
        missing_cells = 0
        multiline_cells = 0

        for row in table["data"]:
            for cell in row:

                total_cells += 1

                if cell is None or cell.strip() == "":
                    missing_cells += 1

                elif "\n" in cell:
                    multiline_cells += 1

        missing_percentage = (
            missing_cells / total_cells * 100
            if total_cells else 0
        )

        results.append({
            "page": table["page_number"],
            "table": table["table_number"],
            "total_cells": total_cells,
            "missing_cells": missing_cells,
            "multiline_cells": multiline_cells,
            "missing_percentage": round(missing_percentage, 2)
        })

    return results

if __name__ == "__main__":

    pdf_path = Path("data/raw/bhp_2025.pdf")

    compare_strategies(pdf_path)