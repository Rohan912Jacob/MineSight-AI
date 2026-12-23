"""Regression checks using the registered documents, without generation."""

from src.company_search import ask, catalogue
from src.index_manager import load_combined_index


def main():
    vectors, rows = load_combined_index()
    docs = catalogue(rows)
    cases = [
        ("How many pages does Fortescue's report have?", ["5 pages"]),
        (
            "How much iron ore did FMG ship in FY25?",
            ["198.4 Mt", "30 Jun 2025", "p. 2"],
        ),
        (
            "What was Fortescue's share of Q4 FY25 shipments?",
            ["54.4 Mt", "Fortescue share"],
        ),
        ("Fortescue Q4 ore mined in kt", ["64,300 kt"]),
        ("Fortescue ore processed in FY25", ["201.1 Mt"]),
        (
            "Compare BHP, Rio Tinto and Fortescue iron ore shipments in 2025",
            ["198.4 Mt", "326.2 Mt", "Unavailable in this snapshot"],
        ),
        ("What was Fortescue's iron ore production in FY25?", ["Which measure"]),
        ("Compare the reports of BHP and Rio Tinto.", ["2,016.7", "883"]),
    ]
    for question, expected in cases:
        result = ask(question, None, vectors, rows, docs)["answer"]
        if not all(value in result for value in expected):
            raise AssertionError((question, result))
        print("PASS", question)


if __name__ == "__main__":
    main()
