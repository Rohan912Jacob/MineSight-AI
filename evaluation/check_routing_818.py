"""Offline scope checks using the registered production snapshot."""
import unittest
from src.volume_scope import volume_scope


class VolumeScopeTests(unittest.TestCase):
    def check(self, query, company="Fortescue"):
        return volume_scope(query, [company], None, {"report": {"company": company, "financial_year": 2025}})

    def test_daily(self):
        for q in ["What was the exact weight of Fortescue ore processed on 17 June 2025 alone?",
                  "How much ore did FMG ship on 2025-06-17?",
                  "Give Fortescue daily shipments", "Fortescue ore mined on 17/06/2025"]:
            with self.subTest(q=q):
                data = self.check(q)
                self.assertEqual(data["route"], "unsupported")
                self.assertIn("daily", data["answer"])
                self.assertFalse(data["records"])

    def test_reporting_dates(self):
        for q in ["Fortescue production for the year ended 30 June 2025",
                  "Fortescue ore processed for the quarter ending 30 June 2025",
                  "Fortescue ore processed as of 17 June 2025",
                  "Average daily shipments in FY25", "Why did output fall on 17 June 2025?"]:
            self.assertIsNone(self.check(q))

    def test_stage_identity(self):
        q = "Can I label Fortescue's FY25 ore processed figure as its iron ore shipments because they are both measured in Mt?"
        result = self.check(q)
        self.assertEqual(result["route"], "structured_analytics")
        for word in ["different stages", "201.1 Mt", "198.4 Mt", "wet metric tonnes", "page 2"]:
            self.assertIn(word, result["answer"])

    def test_quarter(self):
        a = self.check("Are FMG Q4 FY25 ore mined and ore processed interchangeable?")["answer"]
        self.assertIn("64.3 Mt", a)
        self.assertIn("54.4 Mt", a)
        self.assertNotIn("238.9", a)

    def test_no_silent_annual_default(self):
        for period in ("", "FY24", "Q2 FY25", "FY26", "FY25 and FY24"):
            a = self.check(f"Are FMG {period} ore processed and shipments equivalent?")
            self.assertEqual(a["route"], "direct")
            self.assertNotIn("201.1", a["answer"])

    def test_fallthrough(self):
        for q in ["Compare Fortescue FY25 ore mined and processed",
                  "What was FMG's share of Q4 FY25 shipments?",
                  "Is Fortescue Iron Bridge processing equivalent to shipments in FY25?",
                  "How much did Fortescue process in FY25?"]:
            self.assertIsNone(self.check(q))

    def test_no_company(self):
        self.assertIsNone(volume_scope("Daily output", [], None, {}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
