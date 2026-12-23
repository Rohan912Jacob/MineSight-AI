"""No LLM, embeddings or private PDFs needed."""
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

import pymupdf
from src.production_lookup import BHP, RIO, lookup


class ProductionTest(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(filename=BHP, content_type="table", page_number=1,
                          table_number=1, commodity="Copper", text=(
            "Production: Escondida (kt). Quarter performance - Q4 FY25: 23.8. "
            "Full year performance - FY25: 105.9. Full year performance - v FY24: (9%). "
            "Guidance - FY26e: 112 – 120."))]
        self.docs = {name: dict(filename=name, original_filename=name, title="Example",
                                financial_year=2025, company=company)
                     for name, company in [(BHP, "BHP"), ("sample.pdf", RIO)]}

    def ask(self, q, company="BHP"):
        return lookup(q, [company], self.rows, self.docs)

    def test_annual(self):
        self.assertIn("105.9 kt", self.ask("FY25 Escondida copper output"))

    def test_quarter(self):
        self.assertIn("23,800 t", self.ask("Escondida copper production Q4 FY25 in tonnes"))

    def test_range(self):
        self.assertIn("0.112–0.12 Mt", self.ask("Escondida guidance FY26 in Mt"))

    def test_decline(self):
        for q in ["Escondida output FY23", "Escondida Q4 guidance FY26",
                  "BHP copper output at Unknown Mine FY25", "Escondida output FY26",
                  "Escondida output FY25 and FY26", "Escondida iron ore production FY25",
                  "Escondida production Q1 FY25", "Why did Escondida production grow FY25?",
                  "Compare Escondida and Antamina FY25 output"]:
            with self.subTest(q=q):
                self.assertIsNone(self.ask(q))

    def test_duplicate(self):
        self.rows *= 2
        self.assertIsNone(self.ask("Escondida output FY25"))

    def test_growth(self):
        self.assertIn("-9%", self.ask("Escondida copper growth FY25"))

    def test_rio(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((20, 30), (
                    "Rio Tinto releases fourth quarter 2025 production results\n"
                    "Q4 2025 vs Q4 2024 2025 vs 2024 2025 guidance\n"
                    "Copper (consolidated basis) kt 210 +4 % 825 +8 % 830 - 850\n"
                    "Aluminium4 Mt 0.75 +3 % 3.07 +1 % 3 - 4"))
                pdf.save(path)
            with patch("src.production_lookup.report_path", return_value=path):
                self.assertIn("5 kt below", self.ask(
                    "Compare 2025 Rio Tinto copper production with guidance", RIO))
                self.assertIn("3,070 kt", self.ask("Rio Tinto aluminium production in kt 2025", RIO))
                self.assertIsNone(self.ask("Rio Tinto alumina production 2025", RIO))
                self.assertIsNone(self.ask("Rio Tinto copper production at Escondida 2025", RIO))


if __name__ == "__main__":
    unittest.main()
