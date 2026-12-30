"""Offline Phase 9.2 checks. No model or production database required."""
import unittest

from src.intent_validator import extract_periods, validate_intent


def validate(question, **overrides):
    parsed = dict(intent="numerical_lookup", companies=[], operations=[],
                  commodities=[], metrics=["production"], period=None,
                  basis=None, unit=None, scope="unspecified",
                  requires_clarification=False, ranking_direction=None)
    parsed.update(overrides)
    return validate_intent(question, parsed)["validated_intent"]


class ValidationTests(unittest.TestCase):
    def test_quarter_with_end_dates(self):
        result = validate(
            "Compare Fortescue and Rio Tinto iron ore shipments in the fourth "
            "quarter of 2025 on a 100% basis. Identify both quarter ends.",
            period="Q4 FY25", metrics=["shipments"], intent="comparison")
        self.assertEqual(result["period"], "Q4 2025")
        self.assertEqual(result["basis"], "100%")
        self.assertFalse(result["requires_clarification"])

    def test_quarter_forms(self):
        for query, expected in [
            ("Q4 FY25", "Q4 FY25"), ("FY 2025 Q4", "Q4 FY2025"),
            ("fourth-quarter FY25", "Q4 FY25"), ("last quarter of 2025", "Q4 2025"),
            ("Q2 of 2025", "Q2 2025"), ("third quarter in FY25", "Q3 FY25"),
            ("FY26", "FY26"), ("2025", "2025")
        ]:
            with self.subTest(query=query):
                self.assertEqual(extract_periods(query), [expected])

    def test_unresolved_periods(self):
        for phrase in ("Q3 and Q4 2025", "FY24 and FY25", "which quarter in 2025",
                       "quarterly in FY25", "fourth quarter"):
            with self.subTest(phrase=phrase):
                result = validate("BHP copper production " + phrase, period="2025")
                self.assertIsNone(result["period"])
                self.assertTrue(result["requires_clarification"])

    def test_two_products(self):
        result = validate(
            "Compare annual percentage changes in BHP energy coal production "
            "and Rio Tinto alumina production in 2025.",
            intent="comparison", commodities=["energy coal", "alumina"])
        self.assertCountEqual(result["commodities"], ["Energy coal", "Alumina"])
        self.assertEqual(result["metrics"], ["growth"])

    def test_unmentioned_product(self):
        result = validate("BHP copper output FY25", commodities=["alumina", "copper"])
        self.assertEqual(result["commodities"], ["Copper"])

    def test_contribution(self):
        result = validate("What percentage of BHP copper production came from Antamina in FY25?")
        self.assertEqual(result["metrics"], ["production"])

    def test_missing_year(self):
        result = validate("Which company had the highest copper output?", period="2025")
        self.assertIsNone(result["period"])
        self.assertTrue(result["requires_clarification"])

    def test_percent_change_ranking(self):
        result = validate("Which company had the largest year-on-year percentage change in copper production in 2025?")
        self.assertEqual(result["metrics"], ["growth"])
        self.assertEqual(result["intent"], "ranking")


if __name__ == "__main__":
    unittest.main(verbosity=2)
