"""Run offline with synthetic annual records and no generation or retrieval."""
import unittest
from unittest.mock import patch

from src.derived_metrics import derived_response
from src.calculation_router import guidance_comparison, handle_calculation

B, R, F = "BHP", "Rio Tinto", "Fortescue"
DOCS = {c: {"company": c, "title": c + " review"} for c in (B, R, F)}
META = [dict(filename=F, page_number=2, text=(
    "Total shipments of 198.4Mt in FY25, four per cent higher than FY24, "
    "including 191.3Mt of Hematite and 7.1Mt of Iron Bridge Concentrate."))]


def row(company, period, product, site, amount, high=None, unit="Mt", basis="reported"):
    return dict(company=company, filename=company, page=2 if company != B else 1,
                product=product, operation=site, period=period, basis=basis,
                metric="guidance" if high is not None else "production", amount=str(amount),
                upper_bound=None if high is None else str(high), unit=unit, evidence="fixture")


FACTS = [
    row(B, "FY26", "Iron ore", "WAIO", 284, 296, basis="100%"),
    row(B, "FY26", "Iron ore", "WAIO", 251, 262),
    row(B, "FY25", "Steelmaking coal", "BMA", 16.5, 19),
    row(B, "FY25", "Steelmaking coal", "BMA", 18),
    row(R, "2026", "Lithium carbonate equivalent", "Group", 61, 64, "kt", "Rio share"),
    row(R, "2025", "Primary aluminium", "Group", 3380, unit="kt", basis="Rio share"),
    row(R, "2025", "Recycled aluminium", "Group", 269, unit="kt", basis="Rio share"),
    dict(row(F, "FY25", "Iron ore", "Group", 198.4, basis="100%"), metric="shipments"),
] + [row(B, "FY25", "Copper", name, value, unit="kt") for name, value in [
    ("Group", 2016.7), ("Antamina", 118.9), ("Carajás", 9.4), ("Escondida", 1304.9),
    ("Pampa Norte", 267.6), ("Copper South Australia", 315.9)]]

WIDTH = "How wide was BHP’s FY26 reported WAIO production guidance range in Mt?"
REM = "How much of BHP’s FY25 copper production remained after subtracting Escondida and Copper South Australia? Answer in kt."
SHARE = "What percentage of Fortescue’s FY25 group shipments came from Iron Bridge concentrate? Round to two decimal places."
MID = "Calculate the midpoint of Rio Tinto’s 2026 lithium carbonate equivalent guidance in kt."
GAP = "For BHP’s FY25 steelmaking coal, how far above the bottom of its reported FY25 guidance did production land?"


def ask(q, company=B, rows=FACTS, metadata=META):
    with patch("src.derived_metrics.load_facts", return_value=(rows, [])):
        return derived_response(q, [company], metadata, DOCS)


class Arithmetic(unittest.TestCase):
    def check_answer(self, q, company, expected):
        result = ask(q, company)
        self.assertEqual(result["route"], "calculation", result["answer"])
        self.assertIn(expected, result["answer"])
        self.assertIn(company + " review", result["answer"])
        self.assertTrue(result["inputs"])

    def test_width(self):
        self.check_answer(WIDTH, B, "11 Mt")
        self.check_answer(WIDTH.replace("reported", "100% basis"), B, "12 Mt")
        self.check_answer(WIDTH.replace("Mt", "kt"), B, "11,000 kt")

    def test_midpoint(self):
        self.check_answer(MID, R, "62.5 kt")
        self.check_answer(MID.replace("kt", "Mt"), R, "0.0625 Mt")

    def test_floor(self):
        self.check_answer(GAP, B, "1.5 Mt")
        self.check_answer(GAP.replace("bottom", "top"), B, "below the upper")

    def test_remainder(self):
        self.check_answer(REM, B, "395.9 kt")
        self.check_answer(REM.replace("kt", "Mt"), B, "0.3959 Mt")

    def test_signed_difference(self):
        self.check_answer("BHP FY25 copper production Antamina minus Pampa Norte in kt", B, "-148.7 kt")
        self.check_answer("BHP FY25 copper production Pampa Norte minus Antamina in kt", B, "148.7 kt")

    def test_sum(self):
        self.check_answer("Calculate the combined BHP FY25 copper output of Antamina and Carajás in kt.", B, "128.3 kt")

    def test_aluminium(self):
        self.check_answer("By how many kt did Rio Tinto’s 2025 primary aluminium output exceed its recycled aluminium output?", R, "3,111 kt")

    def test_share(self):
        self.check_answer(SHARE, F, "3.58%")
        self.check_answer(SHARE.replace("Iron Bridge concentrate", "Hematite"), F, "96.42%")

    def test_unverified_share(self):
        for meta in ([], [dict(META[0], filename=B)], [dict(META[0], text=META[0]["text"].replace("7.1", "9.1"))]):
            self.assertEqual(ask(SHARE, F, metadata=meta)["route"], "clarification")

    def test_scope_guards(self):
        for q in (WIDTH.replace("reported", ""), WIDTH.replace("FY26", "Q4 FY26"),
                  WIDTH.replace("reported", "reported and 100%"), REM.replace("FY25", "FY26"),
                  REM.replace("Escondida", "Copper South Australia"),
                  REM.replace("Escondida", "Mystery Mine"), REM.replace("kt", "kt and Mt")):
            with self.subTest(q=q):
                self.assertEqual(ask(q)["route"], "clarification")

    def test_bad_data(self):
        for rows in (FACTS[:-1], FACTS + [FACTS[-1]], FACTS[:-1] + [dict(FACTS[-1], amount="NaN")]):
            self.assertEqual(ask(REM, rows=rows)["route"], "clarification")
        self.assertEqual(ask(WIDTH, rows=FACTS + [FACTS[1]])["route"], "clarification")

    def test_existing_routes(self):
        q = "Together, what percentage of BHP's FY25 copper came from Antamina and Carajás?"
        self.assertIsNone(ask(q))
        self.assertIn("6.36%", handle_calculation(q, FACTS)["answer"])
        q = "How far above the top of its 2025 copper guidance did Rio Tinto finish, in kt?"
        self.assertIsNone(ask(q, R))
        self.assertTrue(guidance_comparison(q))
        self.assertIsNone(ask("What was BHP's FY25 copper production?"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
