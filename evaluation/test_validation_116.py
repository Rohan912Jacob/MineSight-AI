import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from evaluation.validate_tables_116 import check
from src.production_store import BHP
from src.data_catalogue import build_catalogue
from src.table_validation import compare

F = dict(filename=BHP,company="Example",page=2,operation="Group",metric="production",
         product="Tin",period="FY29",amount="1500",unit="kt",basis="reported",
         origin="fixture",evidence="fixture")
P = dict(label="Tin (Mt)",commodity="tin",period="FY29",header="Production FY29",
         unit="Mt",raw_value="1.5",guidance=False)


class Validation(unittest.TestCase):
    def status(self,p=P,rows=(F,)):
        return compare(p,2,BHP,"Example",build_catalogue(rows))["status"]

    def test_scaled(self):
        self.assertEqual(self.status(),"agree")

    def test_basis(self):
        rows=[F,dict(F,basis="100%",amount="1900")]
        self.assertEqual(self.status(rows=rows),"ambiguous")
        self.assertEqual(self.status(dict(P,label="Tin (100% basis) Mt"),rows),"different")

    def test_period(self):
        self.assertEqual(self.status(dict(P,period="Q4 FY29")),"no_reference")

    def test_operation(self):
        self.assertEqual(self.status(dict(P,label="Valley Tin Mt")),"no_reference")

    def test_wrong_page(self):
        self.assertEqual(self.status(rows=[dict(F,page=1)]),"other_page")

    def test_shipments(self):
        self.assertEqual(self.status(dict(P,label="Tin shipments Mt")),"no_reference")

    def test_wrong_report(self):
        self.assertEqual(self.status(rows=[dict(F,filename="other")]),"no_reference")

    def test_wet(self):
        self.assertEqual(self.status(dict(P,unit="M wmt")),"unit_review")

    def test_bounds(self):
        rows=[dict(F,metric="guidance",upper_bound="2000")]
        for raw,status in [("1.5 – 2","agree"),("1.5 – 2.1","different"),("2 – 1","invalid_value")]:
            self.assertEqual(self.status(dict(P,guidance=True,raw_value=raw),rows),status)

    def test_digest(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root/"raw").mkdir()
            (root/"raw"/BHP).write_bytes(b"changed")
            with self.assertRaises(ValueError):
                check(dict(filename=BHP,digest="old"),{BHP:{}},build_catalogue([F]),root)
