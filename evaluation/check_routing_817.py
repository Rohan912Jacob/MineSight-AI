"""Offline comparison checks using the project snapshot and registered Rio PDF."""
import unittest
from unittest.mock import patch
from src import structured_comparisons as sc

COAL = "For FY25, compare BHP's reported energy coal and steelmaking coal volumes side by side."
PILBARA = "For Rio Tinto's Pilbara operations in 2025, was more iron ore produced or shipped on a 100% basis? Give both figures."
FMG = "Show both FY25 ore mined and ore processed at Fortescue on the group basis. Which was larger?"
GUIDE = "Compare the upper ends of BHP and Rio Tinto's 2026 copper guidance. Include the year-end for each."


class Comparisons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts, warnings = sc.load_facts()
        if warnings:
            raise AssertionError(warnings)
        cls.docs = {r["filename"]: dict(company=r["company"], financial_year=2025,
                    title=r["company"] + " report") for r in cls.facts}

    def answer(self, question):
        with patch.object(sc, "load_facts", return_value=(self.facts, [])):
            result = sc.structured_comparison(question, None, self.docs)
        self.assertIsNotNone(result)
        self.assertEqual(result["route"], "structured_analytics")
        self.assertIn("page ", result["answer"])
        return result["answer"]

    def test_coal(self):
        a = self.answer(COAL)
        for s in ("NSWEC | 15 Mt", "BMA | 18 Mt", "3 Mt", "reported"):
            self.assertIn(s, a)
        self.assertNotIn("36 Mt", a)

    def test_pilbara(self):
        a = self.answer(PILBARA)
        for s in ("327.3 Mt", "326.2 Mt", "**Production** exceeded **Shipments** by **1.1 Mt", "100%"):
            self.assertIn(s, a)

    def test_pilbara_q4(self):
        a = self.answer("Compare Rio Tinto Pilbara production vs shipments in Q4 2025")
        self.assertIn("**Shipments** exceeded **Production** by **1.6 Mt", a)
        self.assertIn("91.3 Mt", a)

    def test_mining(self):
        a = self.answer(FMG)
        for s in ("238.9 Mt", "201.1 Mt", "**Ore mined** exceeded **Ore processed** by **37.8 Mt", "wet metric tonnes"):
            self.assertIn(s, a)

    def test_unit(self):
        a = self.answer("Compare FMG ore processed and shipments in Q4 FY25 in kt")
        self.assertIn("54,400 kt", a)
        self.assertIn("55,200 kt", a)

    def test_guidance(self):
        a = self.answer(GUIDE)
        for s in ("30 Jun 2026", "31 Dec 2026", "BHP **2,000 kt**", "Rio Tinto **870 kt**"):
            self.assertIn(s, a)

    def test_lower(self):
        a = self.answer(GUIDE.replace("upper", "lower").replace("guidance", "guidance in Mt"))
        self.assertIn("BHP **1.8 Mt**", a)
        self.assertIn("Rio Tinto **0.8 Mt**", a)

    def test_growth_unchanged(self):
        self.assertIn("3 percentage points", self.answer("Compare BHP and Rio Tinto annual copper growth in 2025"))

    def test_missing_and_duplicate(self):
        row = next(r for r in self.facts if r["company"] == "Fortescue"
                   and r["metric"] == "ore processed" and r["period"] == "FY25")
        for facts in ([r for r in self.facts if r is not row], self.facts + [row]):
            data = sc.build_pair(sc.pair_spec(FMG), facts)
            self.assertEqual(data["route"], "unsupported")
            self.assertNotIn("exceeded", data["answer"])

    def test_decline_unsupported(self):
        for q in [COAL.replace("reported", "100%"), PILBARA.replace("100%", "attributable"),
                  FMG.replace("FY25", "FY24"), FMG.replace("FY25", "annual Q4 FY25"),
                  FMG.replace("FY25", "FY25 and FY26"), FMG + " In kt and Mt.",
                  "Compare Fortescue ore mined, processed and shipped in FY25",
                  "Compare BHP steelmaking coal and energy coal costs FY25",
                  "Compare Pilbara shipments and production Q1 2025 Rio Tinto",
                  "Why did BHP energy coal and steelmaking coal differ in FY25?",
                  "Compare the upper ends of BHP and Rio Tinto copper guidance for 2030"]:
            with self.subTest(q=q):
                self.assertIsNone(sc.structured_comparison(q, None, self.docs))


if __name__ == "__main__":
    unittest.main(verbosity=2)
