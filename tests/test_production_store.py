import sqlite3
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import Mock
from src.production_store import BHP, RIO, bhp_facts, publish, signature
from src.production_queries import answer, plan
from src.answer_checks import checked_generate, REFUSAL


def row(product, name, quarter, annual, yoy):
    return dict(
        filename=BHP,
        page_number=1,
        table_number=1,
        content_type="table",
        commodity=product,
        text=f"Production: {name} (Mt)ii. Quarter performance - Q4 FY25: {quarter}. "
        f"Full year performance - FY25: {annual}. Full year performance - v FY24: {yoy}. "
        "Guidance - FY26e: 17 – 21ii.",
    )


class StoreTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test store.db"
        self.rows = [
            row("Iron ore", "WAIO", 11, 44, "3%"),
            row("Iron ore", "WAIO (100% basis)", 13, 52, "2%"),
            row("Iron ore", "Samarco", 2, 8, "1%"),
            row("Energy coal", "Energy coal – NSWEC", 3, 12, "(8%)"),
            row("Steelmaking coal", "Steelmaking coal – BMA", 4, 16, "(6%)"),
        ]
        self.docs = {
            BHP: dict(
                filename=BHP,
                company="BHP",
                title="Test",
                financial_year=2025,
                original_filename=BHP,
            )
        }
        self.facts = list(bhp_facts(self.rows))
        publish(self.path, self.facts, signature(self.rows))

    def ask(self, q):
        return answer(q, ["BHP"], self.rows, self.docs, self.path)

    def test_quarter(self):
        a = self.ask("Compare iron ore output at WAIO and Samarco Q4 FY25")
        self.assertIn("11 Mt", a)
        self.assertIn("2 Mt", a)
        self.assertNotIn("13 Mt", a)

    def test_basis(self):
        a = self.ask("Give both reported and 100% iron ore volumes at WAIO in FY25")
        self.assertIn("44 Mt", a)
        self.assertIn("52 Mt", a)

    def test_growth(self):
        a = self.ask(
            "Which fell more in FY25 energy coal or steelmaking coal production?"
        )
        self.assertIn("-8%", a)
        self.assertIn("NSWEC recorded", a)

    def test_guidance_and_conversion(self):
        self.assertIn("17,000–21,000 kt", self.ask("WAIO iron ore guidance FY26 in kt"))

    def test_stale(self):
        self.rows[0]["text"] += " changed"
        self.assertIsNone(self.ask("WAIO iron ore production FY25"))

    def test_failed_rebuild(self):
        with self.assertRaises(sqlite3.IntegrityError):
            publish(self.path, self.facts * 2, "bad")
        self.assertIn("44 Mt", self.ask("WAIO iron ore production FY25"))

    def test_scope(self):
        for q in [
            "Unknown mine iron ore production FY25",
            "WAIO iron ore production FY27",
            "WAIO iron ore production FY25 and FY26",
            "Why did iron ore production fall FY25?",
            "Compare actual iron ore production vs guidance FY25",
            "WAIO iron ore output Q1 FY25",
            "WAIO iron ore output FY25 in Mt and kt",
            "WAIO iron ore production 2025",
            "WAIO iron ore production in Q4 FY25 full year",
        ]:
            with self.subTest(q=q):
                self.assertIsNone(self.ask(q))

    def test_rio_intent(self):
        request = plan(
            "Rio Tinto bauxite output and third party shipments in 2025", RIO
        )
        self.assertEqual(
            [r[3] for r in request[0]], ["production", "third-party shipments"]
        )
        self.assertIsNone(plan("Rio Tinto bauxite shipments in 2025", RIO))

    def test_drafts(self):
        gen = Mock(
            side_effect=[
                dict(answer=s, input_tokens=1, output_tokens=1, response_time=1)
                for s in ("bad [5]", "wrong [6]")
            ]
        )
        out = checked_generate(gen, "q", "s", [{"text": "test"}], "q")
        self.assertEqual(out["answer"], REFUSAL)
        self.assertEqual(len(out["rejected_drafts"]), 2)
