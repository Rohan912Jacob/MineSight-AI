import unittest
from decimal import Decimal
from tempfile import TemporaryDirectory
from pathlib import Path
from src.analytics_data import observations, convert, load_facts
from src.production_store import publish


def item(metric, value, high=None, **kw):
    base = dict(
        company="BHP",
        filename="bhp_2025.pdf",
        page=1,
        product="Copper",
        operation="Group",
        basis="reported",
        metric=metric,
        period="FY25",
        unit="kt",
        amount=str(value),
        upper_bound=high,
        evidence="Test row",
    )
    return dict(base, **kw)


class AnalyticsTests(unittest.TestCase):
    def test_units(self):
        self.assertEqual(convert("2,016.7", "kt", "Mt"), Decimal("2.0167"))
        self.assertEqual(convert("1.01", "Mt", "kt"), 1010)

    def test_ranges(self):
        for qty, status in [
            (9, "Below"),
            (10, "Within"),
            (12, "Within"),
            (13, "Above"),
        ]:
            rows = observations(
                [item("production", qty), item("guidance", 10, "12")],
                "2025 vs guidance",
            )
            self.assertEqual(rows[0]["status"], status)

    def test_same_scope(self):
        for k, v in [
            ("basis", "100%"),
            ("operation", "Mine"),
            ("period", "Q4 FY25"),
            ("filename", "other.pdf"),
        ]:
            rows = observations(
                [item("production", 15, **{k: v}), item("guidance", 10, "12")],
                "2025 vs guidance",
            )
            self.assertEqual(rows, [])

    def test_periods(self):
        facts = [
            item("production", 22),
            item("production", 12, period="Q4 FY25"),
            item("production", 9, company="Rio Tinto", period="2025"),
        ]
        annual = observations(facts, "Annual production")
        self.assertEqual([r["ending"] for r in annual], ["30 Jun 2025", "31 Dec 2025"])
        self.assertEqual(observations(facts, "Q4 production")[0]["value"], 12)

    def test_shipments(self):
        rows = [item("third-party shipments", 3), item("production", 8)]
        self.assertEqual(
            [x["value"] for x in observations(rows, "Annual shipments")], [3]
        )

    def test_growth(self):
        row = observations([item("growth", -5, unit="%")], "Annual growth", "Mt")[0]
        self.assertEqual((row["display_unit"], row["value"]), ("%", -5))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            observations([item("production", 1)] * 2, "Annual production")

    def test_read_only(self):
        with TemporaryDirectory() as temp:
            p = Path(temp) / "db.sqlite3"
            with self.assertRaises(FileNotFoundError):
                load_facts(p)
            self.assertFalse(p.exists())
            publish(p, [tuple(item("production", 5).values())], "demo")
            before = p.read_bytes()
            self.assertEqual(load_facts(p)[0][0]["amount"], "5")
            with self.assertRaises(ValueError):
                load_facts(p, metadata=[])
            self.assertEqual(before, p.read_bytes())
