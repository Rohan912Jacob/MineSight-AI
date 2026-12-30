"""Offline validator -> planner -> executor -> answer checks with synthetic facts."""
import unittest
from unittest.mock import patch

from src import intelligent_router as router
from src.query_executor import execute_plan

SHIP = ("Which company shipped more iron ore in its fourth quarter of 2025, "
        "Fortescue group or Rio Tinto Pilbara? Use 100% figures and identify the two quarter ends.")
GROW = ("Compare the 2025 annual percentage changes for BHP energy coal production "
        "and Rio Tinto alumina production. Which moved up?")
DOCS = {c: {"company": c, "title": c + " report"} for c in ("Fortescue", "Rio Tinto", "BHP")}


def fact(company, product, operation, basis, period, amount):
    growth = product != "Iron ore"
    return dict(company=company, product=product, operation=operation, basis=basis,
                period=period, amount=str(amount), filename=company, page=1,
                metric="growth" if growth else "shipments", unit="%" if growth else "Mt",
                evidence="fixture", upper_bound=None)


ROWS = [
    fact("Rio Tinto", "Iron ore", "Pilbara", "100%", "Q4 2025", 91.3),
    fact("Fortescue", "Iron ore", "Group", "100%", "Q4 FY25", 55.2),
    fact("Fortescue", "Iron ore", "Group", "Fortescue share", "Q4 FY25", 54.4),
    fact("Rio Tinto", "Iron ore", "Pilbara", "100%", "2025", 326.2),
    fact("BHP", "Energy coal", "NSWEC", "reported", "FY25", -2),
    fact("Rio Tinto", "Alumina", "Group", "Rio share", "2025", 4),
    fact("Rio Tinto", "Energy coal", "Group", "Rio share", "2025", 99),
]


def ask(query, rows=ROWS, **fields):
    parsed = dict(intent="comparison", companies=[], operations=[], commodities=[],
                  metrics=["production"], period=None, basis=None, unit=None,
                  ranking_direction=None, requires_clarification=False, scope="specific")
    parsed.update(fields)
    fixture = dict(parsed_intent=parsed, input_tokens=0, output_tokens=0)
    with patch.object(router, "parse_intent", return_value=fixture), \
            patch.object(router, "load_facts", return_value=(rows, [])):
        return router.intelligent_route(query, [], DOCS)


def shipments(query=SHIP, rows=ROWS):
    return ask(query, rows, operations=["Pilbara"], metrics=["shipments"], period="Q4 FY25")


class Targets(unittest.TestCase):
    def test_scopes_and_periods(self):
        result = shipments()
        self.assertTrue(result["handled"])
        self.assertEqual(result["plan"]["period"], "Q4 2025")
        self.assertEqual(len(result["records"]), 2)
        for text in ("91.3 Mt", "55.2 Mt", "31 Dec 2025", "30 Jun 2025",
                     "Rio Tinto report", "Fortescue report", "wet metric tonnes"):
            self.assertIn(text, result["answer"])
        self.assertNotIn("326.2", result["answer"])
        self.assertNotIn("54.4", result["answer"])

    def test_growth(self):
        result = ask(GROW)
        self.assertEqual(result["route"], "structured_analytics")
        for text in ("Alumina production rose (+4%)", "Energy coal production fell (-2%)",
                     "different dates", "reporting bases differ"):
            self.assertIn(text, result["answer"])
        self.assertNotIn("99%", result["answer"])

    def test_reverse_order(self):
        result = ask("Compare Rio Tinto's alumina production growth with BHP's thermal coal production growth in 2025.")
        self.assertEqual([r["product"] for r in result["records"]], ["Alumina", "Energy coal"])

    def test_unbound_products(self):
        result = ask("Compare BHP and Rio Tinto production growth for energy coal and alumina in 2025.")
        self.assertEqual(result["route"], "clarification")

    def test_ambiguous_scope(self):
        self.assertEqual(shipments(SHIP.replace("Fortescue group", "Fortescue"))["route"], "clarification")

    def test_missing_or_duplicate(self):
        for rows in (ROWS[1:], ROWS + ROWS[:1], [ROWS[0], ROWS[2]]):
            result = shipments(rows=rows)
            self.assertEqual(result["execution_status"], "clarification")
            self.assertFalse(result["records"])
            self.assertNotIn("shipped more", result["answer"])

    def test_tie(self):
        result = shipments(rows=[ROWS[0], dict(ROWS[1], amount="91.3")])
        self.assertIn("equal shipments", result["answer"])

    def test_mixed_volume_blocked(self):
        result = ask("Compare BHP energy coal and Rio Tinto alumina production in 2025.")
        self.assertEqual(result["route"], "clarification")

    def test_invalid_target(self):
        plan = shipments()["plan"]
        plan["targets"][0]["company"] = "BHP"
        self.assertEqual(execute_plan(plan, ROWS)["status"], "clarification")

    def test_lowest_first(self):
        result = ask("Which had the lowest iron ore shipments in Q4 2025 on a 100% basis, "
                     "Fortescue group or Rio Tinto Pilbara?", metrics=["shipments"])
        self.assertEqual(result["records"][0]["company"], "Fortescue")
        self.assertIn("shipped less", result["answer"])

    def test_no_change_single(self):
        result = ask("What was BHP energy coal production growth in FY25?", intent="numerical_lookup")
        self.assertNotIn("targets", result["plan"])
        self.assertEqual(result["route"], "sqlite")
        self.assertIn("-2%", result["answer"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
