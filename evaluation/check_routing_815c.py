"""Exercise real routing and local tables without generation or retrieval."""
from unittest.mock import patch
from src import company_search as router
from src.calculation_router import handle_calculation, overlapping_bases, guidance_comparison


def main():
    vectors, rows = router.load_combined_index()
    docs = router.catalogue(rows)
    cases = [
        ("Together, what percentage of BHP's FY25 copper came from Antamina and Carajás?", "6.36%"),
        ("By how many kt did Copper South Australia exceed Pampa Norte in BHP's FY25 copper figures?", "48.3 kt"),
        ("How many percentage points separated the FY25 copper growth rates at BHP's Carajás and Pampa Norte?", "14 percentage points"),
        ("How far above the top of its 2025 copper guidance did Rio Tinto finish, in kt?", "8 kt above"),
        ("Add BHP's reported and 100% FY25 steelmaking coal production together to get its total. Is that valid?", "double-count"),
        ("What percentage of BHP's copper production came from Escondida in FY25?", "64.70%"),
        ("Rank BHP's copper operations by production in FY25.", "1,304.9 kt"),
    ]
    with (
        patch.object(router, "try_intelligent_route", return_value=None),
        patch.object(router, "retrieve", return_value=[]),
        patch.object(router, "checked_generate", side_effect=AssertionError("Generation blocked")),
    ):
        for question, expected in cases:
            result = router.ask(question, None, vectors, rows, docs)
            answer = result.get("answer") or ""
            if expected not in answer or result.get("engine") not in {
                "analytical_calculation", "production_lookup", "coverage_guard"
            }:
                raise AssertionError((question, result.get("engine"), answer[:350]))
            print("PASS", question)

    facts, _ = router.load_facts(metadata=rows)
    for question in [
        "Together what percentage of BHP FY25 copper came from Antamina and UnknownMine?",
        "Together what percentage of BHP FY25 copper came from Antamina and Antamina?",
        "Together what percentage of BHP Q4 FY25 copper came from Antamina and Carajás?",
        "What percentage of BHP FY25 copper came from Antamina and Carajás separately?",
    ]:
        if handle_calculation(question, facts) is not None:
            raise AssertionError(question)
    if overlapping_bases("Show both reported and 100% production for BHP in FY25."):
        raise AssertionError("A side-by-side comparison should remain available.")
    if guidance_comparison("Did Rio Tinto exceed its 2026 copper guidance?"):
        raise AssertionError("Unverified actuals")
    print("PASS six calculation safeguards")


if __name__ == "__main__":
    main()
