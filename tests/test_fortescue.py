import unittest
from unittest.mock import patch
from src.fortescue import FMG, HEADER, extract, answer
from src.analytics_data import observations

PAGE = (
    "FORTESCUE | JUNE 2025 QUARTERLY PRODUCTION REPORT Page 2 of 5 "
    + HEADER
    + " Total ore mined 120.0 111.0 8 34.0 4 2 Total ore processed 100.0 99.0 1 25.0 3 1 "
    "Total ore shipped 90.0 89.0 1 21.0 4 1 Total ore shipped (Fortescue share) 85.0 83.0 2 20.0 5 2 "
    "Hematite C1 cost Volumes on a 100 per cent basis, unless stated otherwise."
)


def facts():
    keys = "company filename page product operation basis metric period unit amount upper_bound evidence".split()
    return [dict(zip(keys, r)) for r in extract(PAGE, "example.pdf")]


class FortescueTests(unittest.TestCase):
    def test_period(self):
        rows = observations(facts(), "Q4 ore processed", "kt")
        self.assertEqual(
            (len(rows), rows[0]["value"], rows[0]["ending"]), (1, 25000, "30 Jun 2025")
        )

    def test_layout(self):
        for token in ("FY24", "100 per cent", "Total ore mined", "Page 2", "90.0"):
            with self.assertRaises(ValueError):
                extract(PAGE.replace(token, "?"), "example.pdf")

    def test_metrics(self):
        self.assertEqual(len(facts()), 8)
        self.assertFalse(observations(facts(), "Annual production"))

    def test_share(self):
        with patch("src.analytics_data.load_facts", return_value=(facts(), [])):
            result = answer("fmg share of shipments fy25", [FMG], [])
            self.assertIn("85 Mt", result)
            self.assertNotIn("90 Mt", result)

    def test_scope(self):
        with patch("src.analytics_data.load_facts", return_value=(facts(), [])):
            result = answer("compare bhp and fmg shipments", ["BHP", FMG], [])
            self.assertIn("Unavailable", result)
            self.assertIn("90 Mt", result)

    def test_exclusions(self):
        for topic in [
            "fy24",
            "guidance",
            "iron bridge",
            "q2",
            "copper",
            "why",
            "calendar",
            "china",
        ]:
            self.assertIsNone(answer("fmg shipments " + topic, [FMG], []))

    def test_production(self):
        self.assertIn("Which measure", answer("fmg iron ore production", [FMG], []))
