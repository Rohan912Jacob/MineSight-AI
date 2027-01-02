import unittest
from src.data_catalogue import build_catalogue
from src.row_context import review

TITLE = "Operations (M wmt)"
ROW = "Total ore shipped"
FACT = dict(company="Quartz",filename="q.pdf",operation="Group",product="Iron ore",
            basis="100%",metric="shipments",period="FY31",unit="Mt",amount="19",
            page=4,origin="SQLite",evidence=TITLE+" FY31 | "+ROW+" 19 11 7")
SHARE = dict(FACT,basis="Quartz share",evidence=TITLE+" FY31 | "+ROW+" (Quartz share) 19 8 6")


def check(rows, facts=(FACT,SHARE),title=TITLE):
    t=dict(method="ruled",page=4,bbox=[],rows=[[title,"FY31","","Var (%)"],*rows])
    return review(t,build_catalogue(facts),"q.pdf","Quartz")


class Context(unittest.TestCase):
    def test_scope_not_amount(self):
        r=check([[ROW,"","19","4"],[ROW+" (Quartz share)","19","","2"]])
        self.assertEqual([x["basis"] for x in r],["100%","Quartz share"])
        self.assertEqual([x["source"] for x in r],["recovered","partial"])

    def test_wrong_page(self):
        self.assertFalse(check([[ROW,"19","",""]],[dict(FACT,page=3)]))

    def test_different_site(self):
        self.assertFalse(check([[ROW,"19","",""]],title="West (M wmt)"))

    def test_duplicate(self):
        self.assertFalse(check([[ROW,"19","",""],[ROW,"20","",""]]))

    def test_ambiguous_values(self):
        self.assertEqual(check([[ROW,"19","15",""]])[0]["status"],"review")

    def test_conflict(self):
        self.assertEqual(check([[ROW,"19","",""]],[FACT,dict(FACT,amount="18")])[0]["status"],"review")

    def test_wrong_value(self):
        self.assertEqual(check([[ROW,"20","",""]])[0]["reason"],"value difference")

    def test_units(self):
        self.assertEqual(check([[ROW,"19","",""]],[dict(FACT,unit="kt")])[0]["status"],"review")

    def test_unknown(self):
        self.assertFalse(check([["Ore mined","19","",""]]))
