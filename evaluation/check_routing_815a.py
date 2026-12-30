"""Check the Phase 8.15A lookup path with local data and no model calls."""
import re
from unittest.mock import patch
from src import company_search as router


def main():
    vectors, rows = router.load_combined_index()
    docs = router.catalogue(rows)
    failed = []
    cases = [
        ("How many kilotonnes of copper did Pampa Norte contribute to BHP in the June quarter of FY25?", ("73.4", "kt", "q4")),
        ("Give the FY26 guidance interval for BHP's NSW Energy Coal in Mt.", ("14", "16", "mt")),
        ("What tonnage of ore went through Fortescue processing in the twelve months to June 2025?", ("201.1", "mt")),
        ("What did BHP report for Western Australia Nickel production over FY25, in kt?", ("30.2", "kt")),
        ("Express Rio Tinto's consolidated copper production for the last quarter of 2025 in Mt.", ("0.24", "mt", "q4", "consolidated")),
        ("What was BHP's copper production in FY25?", ("2,016.7", "kt")),
    ]
    with (
        patch.object(router, "try_intelligent_route", return_value=None),
        patch.object(router, "retrieve", return_value=[]),
        patch.object(router, "checked_generate", side_effect=AssertionError("Generation blocked")),
    ):
        for question, terms in cases:
            rio = question.startswith("Express Rio Tinto")
            result = router.ask(question, None, vectors, rows, docs)
            answer = str(result.get("answer", "")).lower()
            engine = result.get("engine")
            allowed = {"sqlite", "production_lookup"} if rio else {"sqlite"}
            ok = engine in allowed and all(t in answer for t in terms)
            if rio:
                ok = ok and bool(re.search(r"(?<![\d.,])0\.240*\s+mt\b", answer))
                ok = ok and "q4 2025" in answer and "page 1." in answer
                ok = ok and "0.883" not in answer and "rio tinto" in answer
            print("PASS" if ok else "MISS", engine, question)
            if not ok:
                failed.append(question)
                print(result.get("engine"), answer[:320])
    if failed:
        raise SystemExit(f"{len(failed)} lookup checks need review.")


if __name__ == "__main__":
    main()
