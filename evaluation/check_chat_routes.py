"""Run screenshot prompts through the chat resolver and live database with LLM fallback disabled."""

from unittest.mock import patch
from src import company_search as cs
from src.ore_scope import resolve
from src.index_manager import load_combined_index


def run(rows, docs):
    print("Router", cs.ROUTER_VERSION, cs.__file__)
    history = []
    turns = [
        ("How much iron ore did Fortescue ship in FY25?", ["198.4 Mt"]),
        ("What was FMG's share of Q4 FY25 shipments?", ["54.4 Mt", "Fortescue share"]),
        ("How much ore did Fortescue process in FY25?", ["201.1 Mt"]),
        (
            "Compare BHP, Rio Tinto and Fortescue iron ore shipments in 2025.",
            [
                "198.4 Mt",
                "326.2 Mt",
                "Unavailable in this snapshot",
                "30 Jun",
                "31 Dec",
            ],
        ),
        (
            "which company produced the most combined ore by weight",
            ["No comparable", "BHP", "Fortescue", "Rio Tinto"],
        ),
        ("all of them", ["No comparable", "BHP", "Fortescue", "Rio Tinto"]),
        (
            "no which company had the highest total ore production by weight",
            ["No comparable", "238.9 Mt", "327.3 Mt", "263 Mt"],
        ),
        ("bhp", ["No comparable", "263 Mt"]),
    ]
    with patch.object(
        cs, "retrieve", side_effect=AssertionError("Unexpected retrieval fallback")
    ):
        for i, (text, expected) in enumerate(turns):
            q = resolve(text, history, docs)
            result = cs.ask(q, None, None, rows, docs)
            a = result["answer"]
            if (
                not all(v in a for v in expected)
                or (i < 4 and result.get("engine") != "sqlite")
                or (i == 7 and "Rio Tinto" in a)
            ):
                raise AssertionError((text, q, a))
            print("PASS", text)
            history.extend(
                [
                    dict(role="user", content=text),
                    dict(role="assistant", content=a, resolved_query=q, result=result),
                ]
            )


if __name__ == "__main__":
    _, rows = load_combined_index()
    run(rows, cs.catalogue(rows))
