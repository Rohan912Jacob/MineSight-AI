from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from evaluation.intake_1124 import definitions, intake, reconcile
from evaluation.test_recover_1122 import example
from evaluation.probe_pdf_118 import demo


class Intake(unittest.TestCase):
    def test_combined(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"transfer.pdf"
            example(path)
            data = intake(path)
            self.assertEqual(data["counts"]["aligned_candidates"],8)
            self.assertEqual(data["counts"]["screened_inputs"],2)
            self.assertEqual(data["hints"],{"unclassified":8})
            self.assertEqual(data["status"],"unverified")

    def test_known(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"known.pdf"
            demo(path)
            data = intake(path)
            self.assertEqual(len(data["primary"]),4)
            self.assertEqual(len(data["recovery"]),2)

    def test_unclear(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"transfer.pdf"
            example(path)
            with patch("evaluation.recover_1122.classify",return_value="unclear"):
                data = intake(path,"local")
            self.assertEqual(data["hints"],{"unclear":8})

    def test_no_guess(self):
        self.assertEqual(definitions(["Output (ABC)","A new resource (ABC)"],["ABC"]),{})

    def test_distinct_definitions(self):
        found = definitions(["Fine Mineral Concentrate (FMC)","Filtered Metal Cake (FMC)"],["FMC"])
        self.assertEqual([x["page"] for x in found["FMC"]],[1,2])

    def test_missing_or_duplicate(self):
        c = dict(row=2,column=2,raw_value="34")
        t = dict(page=1,table=1,partial=[c])
        doc = dict(tables=[t])
        with self.assertRaises(ValueError):
            reconcile(doc,[],[])
        item = dict(page=1,table=1,original=c)
        with self.assertRaises(ValueError):
            reconcile(doc,[],[item,item])
        with self.assertRaises(ValueError):
            reconcile(doc,[],[dict(item,original=dict(c,raw_value="35"))])
