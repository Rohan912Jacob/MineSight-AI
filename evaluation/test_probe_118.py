import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf
from evaluation.probe_pdf_118 import demo, demo_ok, probe


class Probe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"sample report.pdf"

    def test_standalone(self):
        demo(self.path)
        original = self.path.read_bytes()
        with patch("sqlite3.connect",side_effect=AssertionError("Database access")):
            result = probe(self.path)
        self.assertTrue(demo_ok(result))
        self.assertEqual(result["digest"],hashlib.sha256(original).hexdigest())
        self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(list(self.path.parent.iterdir()),[self.path])

    def test_trace(self):
        demo(self.path)
        table, = probe(self.path)["tables"]
        for cell in table["proposals"]+table["partial"]:
            self.assertEqual(cell["raw_value"],table["raw_rows"][cell["row"]-1][cell["column"]-1])
        self.assertTrue(all(p["commodity"] is None for p in table["partial"]))

    def test_blank(self):
        with pymupdf.open() as pdf:
            pdf.new_page()
            pdf.save(self.path)
        result = probe(self.path)
        self.assertEqual(result["no_words"],[1])
        self.assertFalse(result["tables"])

    def test_failed_page(self):
        demo(self.path)
        with patch("evaluation.discover_tables_112.discover",side_effect=ValueError("test")):
            result = probe(self.path)
        self.assertEqual(result["summary"]["errors"],1)
        self.assertFalse(demo_ok(result))
