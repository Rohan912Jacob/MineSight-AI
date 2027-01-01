"""Small synthetic transfer screen. Never reads indexed documents or changes chat."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path

from src.catalogue_executor import run_question
from src.catalogue_math import calculate_question
from src.data_catalogue import build_catalogue

# Invented reports. Several near matches make incorrect selections visible.
def fact(page, amount, **changes):
    row = dict(company="Larkspur Minerals", product="Zinc", metric="production",
               operation="Juniper", basis="reported", period="FY34", unit="kt",
               amount=amount, page=page, origin="synthetic", evidence="Synthetic fixture")
    row.update(changes)
    return dict(row, filename=row["company"] + ".pdf")


ROWS = [
    fact(1, "32"), fact(2, "48", basis="100%"),
    fact(3, "7", period="Q4 FY34"), fact(4, "26", operation="Willow"),
    fact(5, "25", period="FY33"),
    fact(6, "20", upper_bound="38", metric="guidance", period="FY35"),
    fact(7, "9", company="Kestrel Ridge", product="Tin", operation="Group"),
    fact(8, "14", product="Tin"), fact(9, "3", metric="shipments"),
]
# Expected operation, ordered source pages, result and output unit.
CASES = [
    ("In tonnes, give the FY34 zinc output of Larkspur Minerals at Juniper on a 100% basis.",
     "lookup", [2], "48000", "t"),
    ("For Juniper at Larkspur Minerals, isolate the reported zinc production for the final quarter of FY34.",
     "lookup", [3], "7", "kt"),
    ("Show Kestrel Ridge group tin production alongside Larkspur Minerals' Juniper zinc production, both as reported for FY34 in kt.",
     "comparison", [7, 1], ["9", "32"], "kt"),
    ("What midpoint in kt does the FY35 reported zinc guidance range imply for Larkspur Minerals at Juniper?",
     "midpoint", [6], "29", "kt"),
    ("For Larkspur Minerals' reported FY34 zinc production, subtract Juniper from Willow in kt.",
     "difference", [4, 1], "-6", "kt"),
    ("At Larkspur Minerals' Juniper site, what was the percentage change in reported zinc output from FY33 to FY34?",
     "percent_change", [5, 1], "28", "%"),
    ("Give the reported zinc production for Larkspur Minerals at Juniper.",
     "clarification", [], None, None),
    ("Give Larkspur Minerals' reported zinc production at Juniper for FY39.",
     "missing", [], None, None),
]


def score(case, result):
    _, op, pages, expected, unit = case
    records = result["records"]
    if not pages:
        return result["status"] == op and not records and result.get("value") is None
    if result["status"] != "success" or result.get("operator", result["action"]) != op:
        return False
    if len(records) != len(pages):
        return False
    for record, page in zip(records, pages):
        row = ROWS[page-1]
        if [s["page"] for s in record["sources"]] != [page]:
            return False
        if any(record[k] != row[k] for k in
               ("company", "product", "period", "metric", "operation", "basis", "filename")):
            return False
    if "operator" in result:
        return result["unit"] == unit and Decimal(result["value"]) == Decimal(expected)
    values = expected if isinstance(expected, list) else [expected]
    return all(r["display_unit"] == unit and Decimal(r["value"]) == Decimal(v)
               for r, v in zip(records, values))


def evaluate(case, catalogue, generate):
    question, op, *_ = case
    run = run_question if op in {"lookup", "comparison", "clarification", "missing"} else calculate_question
    return run(question, catalogue, generate=generate)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--full", action="store_true")
    args = parser.parse_args()
    catalogue = build_catalogue(ROWS)
    if args.check:
        import unittest
        suite = unittest.defaultTestLoader.loadTestsFromName("evaluation.test_transfer_108")
        return int(not unittest.TextTestRunner().run(suite).wasSuccessful())

    from src.llm import generate_response, MODEL_NAME
    folder = Path("data/processed/evaluations/transfer_108")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.jsonl")
    print(path)
    passed = errors = 0
    with path.open("x", encoding="utf-8") as out:
        for i, case in enumerate(CASES, 1):
            item = dict(id=i, question=case[0], model=MODEL_NAME, passed=False)
            def capture(**kwargs):
                response = generate_response(**kwargs)
                item["interpretation"] = response["answer"]
                return response
            try:
                item["result"] = evaluate(case, catalogue, capture)
                item["passed"] = score(case, item["result"])
            except Exception as exc:
                item["error"] = f"{type(exc).__name__}: {exc}"
                errors += 1
            passed += item["passed"]
            print(i, item.get("error") or ("PASS" if item["passed"] else "REVIEW"))
            print(json.dumps(item, ensure_ascii=False), file=out, flush=True)
    print(f"Strict synthetic checks {passed}/{len(CASES)} | errors {errors}")
    print("Review interpretations, including equivalent answers. This is not real-report accuracy.")
    return int(errors > 0)


if __name__ == "__main__":
    raise SystemExit(main())
