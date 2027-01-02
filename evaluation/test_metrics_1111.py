import unittest
from src.metric_semantics import classify
from src.table_semantics import interpret_table
from src.table_validation import dimensions
from evaluation.review_metrics_1111 import review


def cell(label,unit="kt",title="Production"):
    return classify(dict(label=label,unit=unit,header="FY28",guidance=False,commodity="copper"),title)


class Metrics(unittest.TestCase):
    def test_prices(self):
        p=cell("Alumina (US$/t)","t","Realised prices")
        self.assertEqual((p["metric"],p["unit"]),("price_or_currency","US$/t"))

    def test_grade(self):
        p=cell("Silver ore grade processed (g/t, Ag)","t")
        self.assertEqual((p["metric"],p["unit"]),("grade","g/t"))

    def test_distinct(self):
        a=cell("Payable copper equivalent production (kt)4")
        b=cell("Payable copper production (kt)")
        self.assertEqual(a["qualifiers"],["payable","equivalent"])
        self.assertEqual(b["qualifiers"],["payable"])
        self.assertIsNone(dimensions(a))

    def test_hydrate(self):
        p=cell("Alumina hydrate production (kt)")
        self.assertIn("hydrate",p["qualifiers"])
        self.assertIsNone(dimensions(p))

    def test_sales(self):
        self.assertEqual(cell("Copper sales (kt)")["metric"],"sales")
        self.assertEqual(cell("Copper shipments (kt)")["metric"],"shipments")

    def test_ambiguous(self):
        self.assertEqual(cell("Copper (kt)",title="Production and sales")["metric"],"unknown")

    def test_pipeline(self):
        t=interpret_table(dict(method="ruled",page=1,bbox=[],rows=[
            ["Product","FY28"],["Alumina (US$/t)","360"],["Silver grade (g/t)","205"],
            ["Copper sales (kt)","15"]]))
        self.assertEqual(len(t["non_volume"]),2)
        self.assertEqual([r["metric"] for r in t["proposals"]],["sales"])

    def test_preserved(self):
        p=dict(row=2,column=2,raw_value="360",label="Alumina (US$/t)",header="FY24",
               unit="t",guidance=False)
        table=dict(page=3,table=2,raw_rows=[["Prices","FY24"],[p["label"],"360"]],proposals=[p])
        doc=dict(tables=[table],summary=dict(proposals=1))
        r,=review(doc)
        self.assertEqual((r["original_unit"],r["unit"],p["unit"]),("t","US$/t","t"))
        p["raw_value"]="361"
        with self.assertRaises(ValueError):
            review(doc)
