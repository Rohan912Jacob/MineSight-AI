import unittest
from evaluation.audit_probe_1110 import audit


def inspect(label, unit="t", value="10"):
    c = dict(row=2,column=2,label=label,unit=unit,raw_value=value,header="FY31")
    t = dict(page=1,table=1,raw_rows=[["Site A",""],[label,"10"]],proposals=[c])
    return next(audit(dict(tables=[t])))


class Check(unittest.TestCase):
    def test_price(self):
        self.assertIn("price_or_cost",inspect("Alumina (US$/t)")["flags"])

    def test_grade(self):
        self.assertIn("grade_or_rate",inspect("Ore (g/t, Ag)")["flags"])

    def test_equivalent(self):
        self.assertIn("equivalent",inspect("Payable copper equivalent production (kt)4","kt")["flags"])

    def test_hydrate(self):
        self.assertIn("hydrate",inspect("Alumina hydrate production (kt)","kt")["flags"])

    def test_sales(self):
        self.assertIn("sales_or_shipments",inspect("Nickel sales (kt)","kt")["flags"])

    def test_normal(self):
        r=inspect("Zinc production (t)")
        self.assertEqual(r["flags"],[])
        self.assertEqual(r["preceding_heading_candidate"],"Site A")

    def test_changed_cell(self):
        with self.assertRaises(ValueError):
            inspect("Tin",value="11")
