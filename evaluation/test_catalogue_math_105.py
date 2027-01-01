"""No model, network, or production database needed."""
import json
import unittest
from decimal import Decimal
from unittest.mock import Mock
from src.catalogue_math import calculate, calculate_question
from src.data_catalogue import build_catalogue
from evaluation.test_catalogue_intent_103 import A, target

N = dict(A, amount="2.5", unit="kt")
S = dict(A, operation="South", amount="500", unit="t")
G = dict(A, operation="Group", amount="5", unit="kt")
P = {("Delta Metals.pdf","Delta Metals","Tin","production","Q2 FY27","interest"): {"North","South"}}


def run(op, *rows, unit=None, partitions=None):
    payload = dict(operator=op, targets=[target(r, requested_unit=unit) for r in rows], unresolved=[])
    return calculate(payload, build_catalogue(rows), partitions=partitions)


class Arithmetic(unittest.TestCase):
    def test_order(self):
        self.assertEqual(Decimal(run("difference", S, N)["value"]), -2000)
        self.assertEqual(Decimal(run("difference", N, S, unit="Mt")["value"]), Decimal("0.002"))
        self.assertEqual(Decimal(run("absolute_difference", S, N)["value"]), 2000)

    def test_guidance(self):
        g = dict(N, metric="guidance", upper_bound="4.5")
        self.assertEqual(run("width", g, unit="t")["value"], "2000")
        self.assertEqual(run("midpoint", g)["value"], "3.5")
        self.assertFalse(run("difference", g, dict(g, operation="South"))["records"])

    def test_points(self):
        a, b = [dict(r, unit="%", metric="growth", amount=n) for r,n in [(N,"-3"),(S,"9")]]
        result = run("percentage_points", b, a)
        self.assertEqual((result["value"], result["unit"]), ("12","percentage points"))
        self.assertFalse(run("difference", a, b)["records"])

    def test_change(self):
        new = dict(N, period="Q2 FY28", amount="3")
        self.assertEqual(Decimal(run("percent_change", N, new)["value"]), 20)
        for a,b in [(new,N), (dict(N,amount="0"),new), (S,new), (N,dict(new,period="FY28"))]:
            self.assertNotIn("value", run("percent_change", a, b))

    def test_parts(self):
        for op,rows,expected in [("sum",[N,S],3),("share",[G,N,S],60),("remainder",[G,N,S],2)]:
            self.assertEqual(Decimal(run(op,*rows,partitions=P)["value"]), expected)
            self.assertNotIn("value", run(op,*rows))

    def test_unsafe_totals(self):
        for op, rows in [("share",[dict(G,amount="0"),dict(N,amount="0")]),
                         ("sum",[N,G]),("sum",[N,N]),("remainder",[dict(G,amount="1"),N]),
                         ("share",[dict(G,filename="different"),N])]:
            self.assertNotIn("value", run(op,*rows, partitions=P))

    def test_dimensions(self):
        for change in [dict(company="Another"),dict(product="Zinc"),dict(metric="shipments"),
                       dict(period="Q3 FY27"),dict(basis="full"),dict(unit="%")]:
            self.assertFalse(run("difference",N,dict(S,**change))["records"])

    def test_comparison(self):
        r = run("difference", dict(N, period="2027"), dict(S, company="Other", period="2027"))
        self.assertEqual(Decimal(r["value"]), 2)
        self.assertTrue(r["warnings"])
        self.assertEqual(r["records"][0]["sources"][0]["page"], N["page"])

    def test_unknown_site(self):
        p = dict(operator="difference",targets=[target(N),target(S)],unresolved=[])
        self.assertEqual(calculate(p,build_catalogue([N]))["status"], "missing")

    def test_model_boundary(self):
        p = dict(operator="difference",targets=[target(N),target(S)],unresolved=[])
        fake = Mock(return_value={"answer":json.dumps(p)})
        result = calculate_question("North minus South in Q2 FY27",build_catalogue([N,S]),generate=fake)
        fake.assert_called_once()
        self.assertEqual(Decimal(result["value"]), 2)
        with self.assertRaises(ValueError):
            calculate(dict(p,amount=99),build_catalogue([N,S]))
        self.assertNotIn("value",calculate(dict(p,unresolved=["unclear basis"]),build_catalogue([N,S])))
