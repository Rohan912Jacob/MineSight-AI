"""Offline tests with synthetic company names, unfamiliar periods and temporary files."""
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from src.data_catalogue import build_catalogue, load_catalogue
from src.production_store import SCHEMA, signature


def fact(**fields):
    row = dict(company="Example Metals", product="Tin", operation="North",
               metric="production", period="Q2 FY27", basis="reported", unit="t",
               filename="example.pdf", amount="1,200", upper_bound=None,
               origin="SQLite", page=4, evidence="Synthetic source")
    return dict(row, **fields)


class CatalogueTests(unittest.TestCase):
    def test_unfamiliar_scope(self):
        c = build_catalogue([fact(), fact(company="Other", product="Lead", filename="b.pdf")])
        self.assertEqual(c.values("product", company="example  metals"), ("Tin",))
        self.assertEqual(c.resolve(company="Other", product="Tin").status, "missing")
        self.assertEqual(c.resolve(period="Q2 FY27", product="Tin").observation.amount, 1200)
        self.assertFalse(c.select(period="FY27"))

    def test_no_implicit_selection(self):
        for field, other in [("basis", "100%"), ("filename", "b.pdf"), ("unit", "kt"),
                             ("operation", "Group"), ("period", "FY27"), ("metric", "guidance")]:
            with self.subTest(field=field):
                result = build_catalogue([fact(), fact(**{field:other})]).resolve(product="Tin")
                self.assertEqual(result.status, "ambiguous")
                self.assertEqual(result.differences, (field,))
                self.assertIsNone(result.observation)

    def test_duplicate_provenance(self):
        c = build_catalogue([fact(), fact(), fact(origin="PDF summary", page=6, amount="1200.0")])
        self.assertEqual(c.raw_count, 3)
        self.assertEqual([s.page for s in c.resolve(product="Tin").observation.sources], [4, 6])

    def test_conflict(self):
        result = build_catalogue([fact(), fact(amount="1199")]).resolve(company="Example Metals")
        self.assertEqual(result.status, "conflict")
        self.assertIsNone(result.observation)

    def test_guidance(self):
        c = build_catalogue([fact(metric="guidance", upper_bound="1300")])
        self.assertEqual(c.resolve(metric="guidance").observation.upper_bound, 1300)
        self.assertIsNone(c.resolve(metric="production").observation)

    def test_invalid(self):
        for data in [dict(amount="NaN"), dict(amount="inf"), dict(upper_bound="1"),
                     dict(evidence=""), dict(page=0), dict(period="")]:
            with self.assertRaises(ValueError):
                build_catalogue([fact(**data)])
        with self.assertRaises(ValueError):
            build_catalogue([fact()]).select(compny="Typo")

    def test_registered_without_facts(self):
        c = build_catalogue([fact()], [dict(company="Other", filename="other.pdf")], ["partial"])
        self.assertEqual(c.unrepresented, (("Other", "other.pdf"),))
        self.assertEqual(c.warnings, ("partial",))

    def test_read_only_snapshot_and_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite3"
            source = fact(company="Rio Tinto", filename="a"*64 + ".pdf", unit="kt")
            db = sqlite3.connect(path)
            try:
                db.executescript(SCHEMA)
                db.execute("INSERT INTO snapshot VALUES (?)", (signature([]),))
                columns = ("company","filename","page","product","operation","basis","metric",
                           "period","unit","amount","upper_bound","evidence")
                db.execute("INSERT INTO facts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [source[k] for k in columns])
                db.commit()
            finally:
                db.close()
            original = path.read_bytes()
            extra = dict(source, origin="PDF summary", metric="shipments")
            with patch("src.analytics_data.rio_details", return_value=[extra]):
                c = load_catalogue(path, metadata=[])
                self.assertEqual(c.values("metric"), ("production", "shipments"))
                self.assertEqual(c.warnings, ())
                with self.assertRaises(ValueError):
                    load_catalogue(path, metadata=[{"text":"changed"}])
            with patch("src.analytics_data.rio_details", side_effect=ValueError("layout changed")):
                c = load_catalogue(path, metadata=[])
                self.assertEqual(c.raw_count, 1)
                self.assertIn("layout changed", c.warnings[0])
            self.assertEqual(path.read_bytes(), original)
