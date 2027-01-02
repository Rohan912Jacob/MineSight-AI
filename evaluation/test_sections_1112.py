import unittest
from src.operation_context import scopes, section, attach
from evaluation.review_sections_1112 import enrich

A = ["River Mill (63.7% share)","",""]
B = ["South Ridge (100% share)","",""]
DATA = ["Payable copper production (kt)","19","15"]


class Sections(unittest.TestCase):
    def test_switch(self):
        r=scopes([A,DATA,B,DATA])
        self.assertEqual(r[2]["share_percent"],"63.7")
        self.assertEqual(r[4]["operation_candidate"],"South Ridge")
        self.assertEqual(r[4]["heading_row"],3)

    def test_no_inheritance(self):
        for line in (["Other mine","",""],["","",""],["Total","12","5"],["New site (102% share)"]):
            self.assertNotIn(4,scopes([A,DATA,line,DATA]))

    def test_split(self):
        self.assertEqual(scopes([["Plant 5","(40% interest)",""],DATA])[2]["share_percent"],"40")

    def test_basis(self):
        self.assertIsNone(section("Plant 5 (100% basis)",1))
        self.assertFalse(scopes([A,["Ore (100% basis)","2","5"]]))

    def test_grade(self):
        self.assertIsNone(section("Ore grade (17% share)",1))

    def test_merged(self):
        r=scopes([["Ridge (55% share)\nCopper production (kt)","4","7"]])
        self.assertEqual(r[1]["operation_candidate"],"Ridge")

    def test_no_heading(self):
        self.assertFalse(scopes([DATA]))

    def test_non_volume(self):
        t=attach({"non_volume":[dict(row=2)]},[A,DATA])
        self.assertEqual(t["non_volume"][0]["section_context"]["heading_row"],1)

    def test_original(self):
        p=dict(row=2,column=2,raw_value="19",label=DATA[0],header="FY31",
               unit="kt",guidance=False,commodity="copper")
        t=dict(page=4,table=1,raw_rows=[A,DATA],proposals=[p])
        doc=dict(tables=[t],summary=dict(proposals=1))
        r,=enrich(doc)
        self.assertEqual(r["raw_value"],"19")
        self.assertEqual(r["section_context"]["operation_candidate"],"River Mill")
        self.assertNotIn("section_context",p)
        p["label"]="Other"
        with self.assertRaises(ValueError):
            enrich(doc)
