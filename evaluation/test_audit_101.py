import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from evaluation.audit_101 import coverage, periods


class Audit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "sample.sqlite3"

    def test_missing_database_stays_missing(self):
        with self.assertRaises(FileNotFoundError):
            coverage(self.path)
        self.assertFalse(self.path.exists())

    def test_new_company_year_basis_and_duplicate(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE facts(company, product, operation, basis, metric, period, unit, filename)")
            db.executemany("INSERT INTO facts VALUES ('Test Miner','Tin','North',?,'production','Q2 FY27','t',?)",
                           [('reported','one'), ('reported','two'), ('100%','one')])
        before = self.path.read_bytes()
        rows = coverage(self.path)
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0:7], ('Test Miner','Tin','North','reported','production','Q2 FY27','t'))
        self.assertEqual(rows[1][-2:], (2, 2))

    def test_static_no_import(self):
        src = self.root / "src"
        src.mkdir()
        (src / "query_executor.py").write_text(
            "raise RuntimeError('must never import')\ndef resolve_view():\n    return {'Q2 FY27', '2027', 'other'}\n")
        self.assertEqual(dict(periods(self.root))["query_executor"], {'Q2 FY27', '2027'})
