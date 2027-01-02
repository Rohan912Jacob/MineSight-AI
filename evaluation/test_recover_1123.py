import unittest
import pymupdf
from src.volume_candidates import inspect_table


def check(label, heading="Materials", value="37", unit="kt"):
    grid = [["","FY 2032"],[heading,""],[label,value]]
    cell = dict(label=label,row=3,column=2,header="FY 2032",period="FY2032",
                raw_value=value,unit=unit,guidance=False)
    t = dict(page=1,table=1,partial=[cell],raw_rows=grid,bbox=[10,10,480,160])
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for i,line in enumerate(grid):
            for j,text in enumerate(line):
                if text:
                    page.insert_text((35+300*j,40+30*i),text,fontsize=10)
        return next(inspect_table(t,page,True))


class Extended(unittest.TestCase):
    def test_actions(self):
        for word,kind in [("produced","production"),("processed","processing"),
                          ("sold","sales"),("shipped","shipments")]:
            item = check("Dense concentrate "+word+" kt")
            self.assertEqual(item["issues"],[])
            self.assertEqual(item["candidate_label"],"Dense concentrate")
            self.assertEqual(item["metric"],kind)
            self.assertEqual(item["metric_source"],"row")

    def test_qualified(self):
        item = check("Quartz - saleable and upgradeable kt","Production")
        self.assertEqual(item["issues"],[])
        self.assertEqual(item["candidate_label"],"Quartz")
        self.assertEqual(item["qualifier"],"saleable and upgradeable")
        self.assertEqual(item["original"]["raw_value"],"37")

    def test_total(self):
        item = check("Total A/B kt","Sales")
        self.assertTrue(item["aggregate"])
        self.assertIn("aggregate excluded",item["issues"])
        self.assertIsNone(item["candidate_label"])

    def test_context(self):
        for title in ("Sales","Guidance","Revenue","Unit costs"):
            self.assertTrue(check("Quartz produced kt",title)["issues"])

    def test_ambiguous(self):
        for label in ["Quartz and clay kt","Quartz kt","Quartz not sold kt",
                      "Total ore produced kt","Cost per tonne sold $/t","Quartz produced Mt"]:
            self.assertTrue(check(label)["issues"])

    def test_percent(self):
        self.assertTrue(check("Quartz produced kt",value="37%")["issues"])
