from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import pymupdf
from evaluation.probe_pdf_118 import probe
from evaluation.recover_1122 import recover
from src.volume_candidates import sections, product


def example(path):
    grid = [("", "FY 2031","FY 2030"), ("Production","",""),
            ("Quartz kt","20","18"),("Synthetic quartz kt","31","30"),
            ("Sales","",""),("Quartz kt","18","17"),("Synthetic quartz kt","31","29"),
            ("Revenue","",""),("Revenue per tonne sold $/t","340","360")]
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for x in (50,260,375,490):
            page.draw_line((x,60),(x,60+len(grid)*25))
        for i in range(len(grid)+1):
            page.draw_line((50,60+i*25),(490,60+i*25))
        for i,line in enumerate(grid):
            for x,value in zip((55,265,380),line):
                if value:
                    page.insert_text((x,77+i*25),value,fontsize=10)
        pdf.save(path)


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"synthetic.pdf"
            example(path)
            cls.doc = probe(path)
            cls.content = path.read_bytes()

    def test_transfer(self):
        items = recover(self.doc,self.content)
        self.assertEqual(len(items),8)
        self.assertEqual([x["issues"] for x in items],[[]]*8)
        self.assertEqual([x["section"][2] for x in items],["production"]*4+["sales"]*4)
        self.assertEqual(items[2]["candidate_label"],"Synthetic quartz")
        self.assertEqual(items[4]["original"]["raw_value"],"18")
        self.assertEqual(self.doc["summary"]["non_volume"],2)

    def test_reset(self):
        self.assertEqual(set(sections([["Sales"],["X","4"],["Costs"],["Y","8"]])),{2})

    def test_exclude(self):
        for label in ("Total ore kt","Metal A/B kt","Margin kt","Price $/t","Water %","Quartz Mt"):
            self.assertIsNone(product(label,"kt"))

    def test_digest(self):
        self.assertRaises(ValueError,recover,self.doc,b"other")

    def test_hint(self):
        with patch("evaluation.recover_1122.classify",return_value="operation") as call:
            items = recover(self.doc,self.content,"local")
            self.assertEqual(call.call_count,2)
            self.assertTrue(all(i["hint"]=="operation" and i["status"]=="unverified" for i in items))

    def test_pdf_mismatch(self):
        import copy
        doc = copy.deepcopy(self.doc)
        t = doc["tables"][0]
        c = t["partial"][0]
        t["raw_rows"][c["row"]-1][c["column"]-1] = c["raw_value"] = "333"
        self.assertIn("PDF alignment uncertain",recover(doc,self.content)[0]["issues"])
