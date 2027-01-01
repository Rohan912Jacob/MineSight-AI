"""Check current interval arithmetic without generation or any database writes."""
from collections import Counter
from decimal import Decimal
from src.catalogue_intent import FIELDS
from src.catalogue_math import calculate
from src.data_catalogue import load_catalogue


def main():
    catalogue = load_catalogue()
    counts = Counter()
    for row in catalogue.observations:
        if row.upper_bound is None:
            continue
        target = {field: getattr(row, field) for field in FIELDS}
        target["requested_unit"] = None
        for operator in ("width", "midpoint"):
            result = calculate(dict(operator=operator, targets=[target], unresolved=[]), catalogue)
            counts[result["status"]] += 1
            if result["status"] != "success":
                if "value" in result:
                    raise AssertionError("Unexpected answer for unresolved interval")
                continue
            n = Decimal(result["value"])
            recovered = row.amount + n if operator == "width" else 2*n - row.amount
            if recovered != row.upper_bound or result["unit"] != row.unit:
                raise AssertionError("Source interval mismatch")
    print("Interval calculations", dict(counts))
    print("Each interval checks width and midpoint. No natural-language evaluation.")
    for warning in catalogue.warnings:
        print("Warning:", warning)


if __name__ == "__main__":
    main()
