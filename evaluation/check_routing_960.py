"""Local evidence and conversion checks. No index or generation needed."""
import sqlite3
import unittest
from unittest.mock import Mock

from src.answer_checks import issue
from src.company_search import lookup_wording
from src.evidence_grounding import grounded_response
from src.production_queries import plan, render
from src.report_evidence import extract

B, R, F = "BHP", "Rio Tinto", "Fortescue"
DECISION = ("Fortescue has determined that the Arizona Hydrogen Project in the United States "
            "and PEM50 Project in Gladstone, Australia will not proceed.")
LAND = " An assessment is underway to repurpose the assets and the land."
PROJECTS = "Which two energy projects did Fortescue decide to discontinue?"
SALE = "What was the sale price of Fortescue's Arizona Hydrogen assets?"
POWER = ("At the Bell Bay smelter in Tasmania, we secured an extension of the hydro power contract. "
         "We continue regular discussions with Hydro Tasmania to secure a new power agreement.")
COST = ("Hematite C1 cost of US$16.29/wmt in Q4 FY25 was seven per cent lower than the "
        "previous quarter reflecting the strong operational performance.")


def doc(company):
    return {"x": dict(company=company, title="Review", financial_year=2025, original_filename="x", filename="x")}


def row(text, company=F):
    return dict(text=text, company=company, filename="x", page_number=4, content_type="text")


def lookup(q, text, company=F):
    return extract(q, company, doc(company), [row(text, company)], lambda a: dict(answer=a))


class Evidence(unittest.TestCase):
    def test_direct(self):
        retrieve = Mock(side_effect=AssertionError("No retrieval expected"))
        result = grounded_response(PROJECTS, doc(F), [row(DECISION)], None, None, [F],
                                   retrieve, lambda a: dict(answer=a))
        self.assertEqual(result["sources"][0]["text"], DECISION)
        self.assertIn("page 4", result["answer"])
        self.assertIn("[1]", result["answer"])
        retrieve.assert_not_called()

    def test_sale(self):
        self.assertIsNone(lookup(SALE, DECISION))
        self.assertIn("does not establish", lookup(SALE, DECISION + LAND)["answer"])
        self.assertTrue(issue("Fortescue sold the land [1].", [row(DECISION + LAND)], SALE))

    def test_incomplete(self):
        self.assertIsNone(lookup(SALE, DECISION + " […] " + LAND))
        self.assertIsNone(lookup(PROJECTS, DECISION[:-1]))

    def test_wrong_scope(self):
        for bad in (row(DECISION, B), dict(row(DECISION), filename="other"),
                    dict(row(DECISION), page_number=None), dict(row(DECISION), content_type="table")):
            self.assertIsNone(extract(PROJECTS, F, doc(F), [bad], dict))
        self.assertIsNone(lookup(PROJECTS + " In FY24.", DECISION))

    def test_bell_bay(self):
        q = "What remained unresolved after Rio Tinto extended the Bell Bay power contract?"
        self.assertIn("Hydro Tasmania", lookup(q, POWER, R)["answer"])
        self.assertIsNone(lookup(q, POWER.split(". ")[0] + ".", R))

    def test_cost(self):
        q = "Why did Fortescue Hematite C1 cost fall in Q4 FY25?"
        self.assertIn("operational performance", lookup(q, COST)["answer"])
        self.assertIsNone(lookup(q.replace("Q4", "Q1"), COST))
        self.assertIsNone(lookup(q, COST + " " + COST.replace("16.29", "15.29")))

    def test_bauxite(self):
        q = "How did Rio Tinto explain record annual bauxite production in 2025?"
        quote = "Full year 2025: new annual production record of 62.4 Mt reflected stable performance."
        self.assertIsNone(lookup(q, quote, R))
        self.assertIn(quote, lookup(q, "Bauxite • Q4: robust performance. • " + quote, R)["answer"])

    def test_samarco(self):
        q = "What operational change drove BHP production growth at Samarco in FY25?"
        t = "The ramp up of the second concentrator at Samarco ahead of schedule contributed to iron ore production."
        self.assertIn("second concentrator", lookup(q, t, B)["answer"])

    def test_spence(self):
        q = "How did BHP explain the Spence production increase in Q4 FY25?"
        t = "Q3 FY25 513 kt Copper SA achieved record copper production in Q4. Spence production also increased driven by higher concentrator feed grade."
        self.assertIn("concentrator feed", lookup(q, t, B)["answer"])
        self.assertIsNone(lookup(q, "Spence production increased due to stacked feed grade.", B))

    def test_units(self):
        hits = [row("Output was 883 kt.", R)]
        self.assertTrue(issue("Rio Tinto produced 883 Mt [1].", hits, ""))
        self.assertIsNone(issue("Rio Tinto produced 883 kt [1].", hits, ""))

    def test_company_coverage(self):
        self.assertTrue(issue("BHP and Rio Tinto reported growth [1].", [row("Growth", B)], ""))

    def test_sql_conversion(self):
        q = "In Mt, how much bauxite did Rio Tinto ship to third parties in Q4 2025 on its share basis?"
        request = plan(lookup_wording(q, [R]), R)
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE facts(company, filename, product, operation, basis, metric, period, amount, unit, upper_bound, page)")
        db.execute("INSERT INTO facts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (R, "x", "Bauxite", "Group", "Rio share", "third-party shipments", "Q4 2025", "10532", "kt", None, 8))
        self.assertIn("10.532 Mt", render(db, *request, R, doc(R)["x"]))

    def test_quarter_forms(self):
        for company, query, expect in [
            (B, "How much energy coal did BHP report for the quarter ending 30 June 2025 at NSWEC?", "Q4 FY25"),
            (R, "In the final three months of 2025, what was Rio Tinto’s borates output on a B2O3 content basis?", "Q4 2025"),
        ]:
            self.assertEqual(plan(lookup_wording(query, [company]), company)[0][0][-1], expect)


if __name__ == "__main__":
    unittest.main(verbosity=2)
