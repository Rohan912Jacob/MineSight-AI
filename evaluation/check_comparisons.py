"""Local check of MineSight routing with real reports and no model inference."""
from decimal import Decimal
from unittest.mock import patch
from contextlib import ExitStack


def main():
    from src.company_search import ask, catalogue
    from src.index_manager import load_combined_index
    vectors, metadata = load_combined_index()
    docs = catalogue(metadata)
    cases = [
        (30, "Compare BHP and Rio Tinto copper guidance for 2026 in kt.",
         {"BHP":("FY26","reported","1800","2000","kt"),
          "Rio Tinto":("2026","consolidated","800","870","kt")}),
        (31, "Compare the 2025 copper growth rates of Rio Tinto and BHP in percent.",
         {"BHP":("FY25","reported","8",None,"%"),
          "Rio Tinto":("2025","consolidated","11",None,"%")}),
    ]
    with ExitStack() as stack:
        for name in ("src.company_search.try_intelligent_route","src.company_search.retrieve"):
            stack.enter_context(patch(name,side_effect=AssertionError("Unexpected fallback to "+name)))
        for number, question, expected in cases:
            result = ask(question,None,vectors,metadata,docs)
            print(result.get("answer"))
            rows = result.get("records",[])
            if (result.get("route") != "structured_analytics" or result.get("engine") != "sqlite"
                    or len(rows) != 2 or {r["company"] for r in rows} != set(expected)):
                raise AssertionError(f"Case {number} did not return two structured company records")
            for r in rows:
                period,basis,low,high,unit = expected[r["company"]]
                if (r["operation"] != "Group" or r["product"] != "Copper"
                        or r["metric"] != ("guidance" if high else "growth")
                        or r["period"] != period or r["basis"] != basis
                        or r["display_unit"] != unit or r["value"] != Decimal(low)
                        or r["high"] != (Decimal(high) if high else None)):
                    raise AssertionError(f"Unexpected record for case {number}: {r}")
            print(f"PASS case {number}")


if __name__ == "__main__":
    main()
