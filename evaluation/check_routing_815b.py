"""Offline checks for FY25 BHP ownership and period filters."""
from unittest.mock import patch
from src import company_search as router
from src.production_queries import plan


def main():
    for phrase in [
        "BHP WAIO production FY25 excluding the full ownership figure",
        "BHP WAIO production Q3 FY25 100% basis",
        "BHP WAIO production FY25 100% basis in kt and Mt",
        "BHP Samarco production Q4 FY25 annual 100% basis",
    ]:
        if plan(phrase, "BHP"):
            raise AssertionError(phrase)
    print("PASS four unsupported or ambiguous SQL requests declined")
    vectors, rows = router.load_combined_index()
    docs = router.catalogue(rows)
    cases = [
        ("Convert BHP's reported FY25 WAIO production to kilotonnes, excluding the full ownership figure.",
         ["256,600 kt", "reported"], ["290,000", "100%"]),
        ("In kt, how much iron ore did Samarco produce in Q4 FY25 on a 100% basis according to BHP?",
         ["no verified", "Q4 FY25", "100%"], ["2,000 kt", "12,800 kt"]),
        ("BHP WAIO production on a 100% basis in the June quarter of FY25 in kt",
         ["77,500 kt", "Q4 FY25", "100%"], ["68,300 kt"]),
        ("BHP Samarco production FY25 on a 100% basis in kt",
         ["12,800 kt", "FY25", "100%"], ["6,400 kt"]),
        ("BHP WAIO production FY25 reported and 100% basis in kt",
         ["256,600 kt", "290,000 kt", "reported", "100%"], []),
    ]
    with (
        patch.object(router, "try_intelligent_route", return_value=None),
        patch.object(router, "retrieve", return_value=[]),
        patch.object(router, "checked_generate", side_effect=AssertionError("Generation blocked")),
    ):
        for question, required, excluded in cases:
            result = router.ask(question, None, vectors, rows, docs)
            answer = result.get("answer") or ""
            if (result.get("engine") != "sqlite" or not all(v in answer for v in required)
                    or any(v in answer for v in excluded)):
                raise AssertionError((question, result.get("engine"), answer[:400]))
            print("PASS", question)


if __name__ == "__main__":
    main()
