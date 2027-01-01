"""Offline check of all current catalogue observations. No model or index loading."""
from src.data_catalogue import load_catalogue
from src.catalogue_intent import FIELDS
from src.catalogue_executor import execute_request


def main():
    from collections import Counter
    from decimal import Decimal
    catalogue = load_catalogue()
    counts = Counter()
    for row in catalogue.observations:
        target = {k: getattr(row, k) for k in FIELDS}
        target["requested_unit"] = None
        result = execute_request(dict(action="lookup", targets=[target], unresolved=[]), catalogue)
        counts[result["status"]] += 1
        if result["status"] != "success":
            if result["records"]:
                raise AssertionError("Unresolved target returned data")
            continue
        record, = result["records"]
        if (record["filename"] != row.filename or Decimal(record["value"]) != row.amount
                or record["display_unit"] != row.unit or not record["sources"]
                or (None if record["high"] is None else Decimal(record["high"])) != row.upper_bound):
            raise AssertionError("Round-trip mismatch")
    print("Phase 10.4 | Exact catalogue lookups", dict(counts))
    print("Checked", len(catalogue.observations), "observations. No natural-language scoring.")
    for warning in catalogue.warnings:
        print("Warning:", warning)


if __name__ == "__main__":
    main()
