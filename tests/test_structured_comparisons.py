"""Offline regression tests for structured group comparisons."""
import unittest
from unittest.mock import patch

from src.structured_comparisons import comparison_spec, build_comparison, structured_comparison

GUIDE = "Compare BHP and Rio Tinto copper guidance for 2026 in kt."
GROW = "Compare the 2025 copper growth rates of Rio Tinto and BHP in percent."


def fact(company, value, high=None, **changes):
    bhp = company == "BHP"
    row = dict(company=company, operation="Group", product="Copper",
               metric="guidance" if high else "growth",
               basis="reported" if bhp else "consolidated",
               period=(("FY26" if bhp else "2026") if high else ("FY25" if bhp else "2025")),
               unit="kt" if high else "%", amount=value, upper_bound=high,
               filename=company+".pdf", page=1, evidence="test fixture")
    row.update(changes)
    return row


ROWS = [
    fact("BHP","310","340",operation="Copper South Australia"),
    fact("Rio Tinto","8",product="Copper equivalent"),
    fact("BHP","1800","2000"),
    fact("Rio Tinto","800","870"),
    fact("BHP","8"),
    fact("Rio Tinto","11"),
]


class ComparisonTests(unittest.TestCase):
    def test_group(self):
        result = build_comparison(comparison_spec(GUIDE), ROWS)
        self.assertIn("1,800–2,000 kt",result["answer"])
        self.assertIn("800–870 kt",result["answer"])
        self.assertNotIn("310–340",result["answer"])
        self.assertTrue(all(r["operation"] == "Group" for r in result["records"]))

    def test_growth(self):
        result = build_comparison(comparison_spec(GROW), ROWS)
        self.assertEqual({r["company"]:r["value"] for r in result["records"]},
                         {"Rio Tinto":11, "BHP":8})
        self.assertIn("3 percentage points", result["answer"])

    def test_conversion(self):
        result = build_comparison(comparison_spec(GUIDE.replace("kt","Mt")), ROWS)
        self.assertIn("1.8–2 Mt",result["answer"])
        self.assertIn("0.8–0.87 Mt",result["answer"])

    def test_missing_group(self):
        result = build_comparison(comparison_spec(GUIDE), ROWS[:2]+ROWS[3:])
        self.assertEqual(result["missing_companies"],["BHP"])
        self.assertEqual(result["route"],"unsupported")

    def test_duplicate(self):
        result = build_comparison(comparison_spec(GROW), ROWS+[ROWS[-1]])
        self.assertIn("Conflicting records", result["answer"])
        self.assertNotIn("higher annual", result["answer"])

    def test_incompatible(self):
        for change in [dict(basis="100%"),dict(period="Q4 2025")]:
            result = build_comparison(comparison_spec(GROW),ROWS[:-1]+[fact("Rio Tinto","99",**change)])
            self.assertEqual(result["missing_companies"], ["Rio Tinto"])

    def test_fallthrough(self):
        for q in [GUIDE.replace("BHP","BHP Escondida"), GROW.replace("copper","CuEq"),
                  GUIDE.replace("2026","2030"), GROW.replace("Rio Tinto","Fortescue"),
                  "Why did Rio Tinto copper production grow?",
                  "Compare BHP and Rio Tinto Q4 copper growth in 2025.",
                  "Compare BHP and Rio Tinto 2025 copper production.",
                  "Compare BHP and Rio Tinto copper guidance for 2026 in tonnes."]:
            with self.subTest(q=q):
                self.assertIsNone(comparison_spec(q))

    @patch("src.structured_comparisons.load_facts",return_value=(ROWS,[]))
    def test_metadata(self, load):
        docs = {c+".pdf":dict(company=c, financial_year=2025, title=c+" review")
                for c in ("Rio Tinto","BHP")}
        result = structured_comparison(GUIDE,[],docs)
        load.assert_called_once_with(metadata=[])
        self.assertIn("BHP review, page 1",result["answer"])
        self.assertEqual(result["route"],"structured_analytics")


if __name__ == "__main__":
    unittest.main()
