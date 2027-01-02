"""Merged-header regression and independent layout checks."""
import unittest
from src.table_semantics import interpret_table


def fixture():
    return [["Production Quarter performance","","","","Full year performance","","Guidance",""],
            ["Q4 FY25 v Q3 FY25 v Q4 FY24","","","","FY25 v FY24","","FY25e FY26e",""],
            ["Copper (kt)","516.2","1%","2%","2,016.7","8%","1,845 – 2,045","1,800 – 2,000"]]


def read(rows):
    return interpret_table(dict(method="ruled",page=1,bbox=[10,10,200,200],rows=rows))


class Headers(unittest.TestCase):
    def test_shared_sample(self):
        r=read(fixture())
        self.assertEqual([(p["column"],p["period"],p["guidance"],p["raw_value"]) for p in r["proposals"]],
            [(2,"Q4 FY25",False,"516.2"),(5,"FY25",False,"2,016.7"),
             (7,"FY25",True,"1,845 – 2,045"),(8,"FY26",True,"1,800 – 2,000")])
        self.assertEqual([(p["period"],p["against"]) for p in r["comparisons"]],
                         [("Q4 FY25","Q3 FY25"),("Q4 FY25","Q4 FY24"),("FY25","FY24")])
        self.assertEqual(r["headers"],fixture()[:2])

    def test_calendar(self):
        r=read([["Annual output","","","Forecast"],["2032 vs 2031","","","2033"],
                ["Zinc (Mt)","2.5","−3%","2.2 - 2.9"]])
        self.assertEqual([p["period"] for p in r["proposals"]],["2032","2033"])
        self.assertEqual(r["comparisons"][0]["raw_value"],"−3%")

    def test_empty_slot(self):
        rows=fixture()
        rows[2][2]="—"
        self.assertEqual(len(read(rows)["proposals"]),4)

    def test_missing_header(self):
        rows=fixture()
        rows[1][4]="FY25"
        self.assertFalse(read(rows)["proposals"])

    def test_shift(self):
        rows=fixture()
        rows[2][4],rows[2][5]=rows[2][5],rows[2][4]
        self.assertFalse(read(rows)["proposals"])

    def test_inverted(self):
        rows=fixture()
        rows[2][7]="11 - 9"
        self.assertFalse(read(rows)["proposals"])

    def test_new_subject(self):
        r=read([["Description","","","H2 FY25 impacti (US$M)"],["","Unit costs","",""],
                ["Cost guidance notes","","","45"]])
        self.assertFalse(r["proposals"])

    def test_unknown_product(self):
        rows=fixture()
        rows[2][0]="Ore streams (kt)"
        r=read(rows)
        self.assertFalse(r["proposals"])
        self.assertEqual(len(r["partial"]),4)

    def test_wrong_grain(self):
        rows=fixture()
        rows[1][4]="Q2 FY25 v Q2 FY24"
        self.assertFalse(read(rows)["proposals"])
