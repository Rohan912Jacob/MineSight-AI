import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import pymupdf
from evaluation.probe_pdf_118 import demo, probe
from evaluation.screen_1118 import screen
from src.semantic_screen import semantic, geometry


def cell(**kw):
    row = dict(label="Zinc (kt)", metric="unknown", unit="kt", reporting_type="actual",
               raw_value="518", header="FY31", period="FY31", row=2)
    return dict(row, **kw)


class Screen(unittest.TestCase):
    def test_titles(self):
        for title, expected in [("Production summary","production"),("Sales volumes","sales"),
                                ("Annual shipments","shipments")]:
            self.assertEqual(semantic(cell(),title), (expected,"actual",[]))

    def test_guidance(self):
        self.assertEqual(semantic(cell(),"Production guidance"),("production","guidance",[]))
        self.assertTrue(semantic(cell(header="FY31 actual"),"Production guidance")[2])

    def test_mixed(self):
        self.assertTrue(semantic(cell(),"Production and sales")[2])
        self.assertTrue(semantic(cell(metric="sales"),"Production summary")[2])

    def test_ownership(self):
        for changes in [dict(raw_value="45%"),dict(header="Ownership %"),dict(label="Interest (kt)")]:
            self.assertTrue(semantic(cell(**changes),"Production summary")[2])

    def test_currency(self):
        r = cell(metric="price_or_currency",label="Tin (US$/t)",unit="US$/t")
        self.assertEqual(semantic(r,"Realised prices19"),("realised_price","actual",[]))
        self.assertTrue(semantic(r,"Production")[2])
        self.assertTrue(semantic(cell(),"Realized prices")[2])

    def test_inventory(self):
        self.assertEqual(semantic(cell(label="Zinc inventory (kt)"),"Production")[0],"unknown")

    def test_repeated(self):
        with pymupdf.open() as doc:
            p = doc.new_page()
            for y,line in enumerate([["", "FY30", "FY31"],["Zinc (kt)","222","518"],
                                     ["Zinc (kt)","518","111"]]):
                for x,value in enumerate(line):
                    if value:
                        p.insert_text((50+100*x,50+25*y),value)
            t = dict(bbox=[20,10,350,130],raw_rows=[[""],["Zinc (kt)"],["Zinc (kt)"]])
            self.assertTrue(geometry(p,t,cell()))
            self.assertIsNone(geometry(p,t,cell(row=3)))
            self.assertIsNone(geometry(p,t,cell(raw_value="18")))
            self.assertIsNone(geometry(p,t,cell(period="FY30",header="FY30")))

    def test_replay(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"example.pdf"
            demo(path)
            doc = probe(path)
            original = copy.deepcopy(doc)
            with patch("evaluation.screen_1118.suggest") as mock:
                items = screen(doc,path.read_bytes())
                mock.assert_not_called()
            split = copy.deepcopy(doc)
            t = split["tables"][0]
            t["non_volume"] = [t["proposals"].pop()]
            split["summary"]["proposals"] -= 1
            self.assertEqual(len(screen(split,path.read_bytes())),4)
            self.assertEqual(doc,original)
            self.assertEqual(len(items),4)
            self.assertTrue(all(x["alignment"] for x in items))
            self.assertRaises(ValueError,screen,doc,b"wrong PDF")
            doc["tables"][0]["raw_rows"][1][1] = "999"
            self.assertRaises(ValueError,screen,doc,path.read_bytes())

    def test_advisory_only(self):
        r = cell(page=1, table=1, column=2, section_context={"name":"Mine"}, operation_link=None)
        with pymupdf.open() as pdf:
            pdf.new_page()
            content = pdf.tobytes()
        with patch("evaluation.screen_1118.replay",return_value=([r],[])), \
             patch("evaluation.screen_1118.above",return_value=None), \
             patch("evaluation.screen_1118.geometry",return_value={"value":[1,2,3]}), \
             patch("evaluation.screen_1118.suggest",return_value="sales"):
            result = screen(dict(tables=[dict(page=1,table=1)]),content,"local")[0]
            self.assertEqual(result["ollama_hint"],"sales")
            self.assertEqual(result["proposed_metric"],"unknown")
            self.assertEqual(result["status"],"flagged")
