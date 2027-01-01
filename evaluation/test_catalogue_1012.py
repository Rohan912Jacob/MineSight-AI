"""Unrelated fixtures for model boundary checks."""
import json
import unittest
from unittest.mock import Mock
from decimal import Decimal
from evaluation.test_catalogue_intent_103 import A, target, request
from src.catalogue_executor import run_question
from src.catalogue_math import calculate_question
from src.data_catalogue import build_catalogue

X = dict(A, product="Magnesium", amount="40", basis="reported")
Y = dict(X, basis="100%", amount="50")
Q = "Delta Metals North magnesium production Q2 FY27"


def run(question, rows, payload):
    fake = Mock(return_value=dict(answer=json.dumps(payload)))
    func = calculate_question if "operator" in payload else run_question
    return func(question, build_catalogue(rows), generate=fake)


class Grounding(unittest.TestCase):
    def test_unasked_basis(self):
        r = run(Q, [X,Y], request(target(X)))
        self.assertEqual(r["status"], "clarification")
        self.assertIn("100%", r["issues"][0])
        self.assertFalse(r["records"])

    def test_select_full(self):
        self.assertEqual(run(Q+" 100%", [X,Y], request(target(Y)))["status"], "success")

    def test_wrong_basis(self):
        self.assertFalse(run(Q+" 100%", [X,Y], request(target(X)))["records"])

    def test_missing_second_basis(self):
        self.assertFalse(run(Q+" reported and 100%", [X,Y], request(target(X)))["records"])

    def test_clipped(self):
        r = run(Q+" reported and 100%", [X,Y], request(target(X),target(Y,product="Magn"),action="comparison"))
        self.assertEqual(len(r["records"]),2)

    def test_unknown_product(self):
        self.assertFalse(run(Q.replace("magnesium","Magn"),[X],request(target(X,product="Magn")))["records"])

    def test_role_swap(self):
        r = run(Q,[X],request(target(X,company="North",operation="Delta Metals")))
        self.assertEqual(r["status"],"success")

    def test_no_owner_guess(self):
        self.assertFalse(run("North magnesium Q2 FY27",[X],request(target(X,company="North")))["records"])

    def test_rates(self):
        a = dict(X,metric="growth",unit="%",amount="2")
        b = dict(a,operation="West",amount="6")
        r = run("Delta Metals North minus West magnesium growth Q2 FY27 in percentage points",
                [a,b],dict(operator="difference",unresolved=[],targets=[
                    target(f,company=f["operation"],requested_unit="%") for f in (a,b)]))
        self.assertEqual((Decimal(r["value"]),r["unit"]),(-4,"percentage points"))

    def test_percentage_result(self):
        old = dict(X,period="Q2 FY26",amount="50")
        for op in ("percent_change","percentage_points"):
            r = run("Delta Metals North magnesium percentage change Q2 FY26 to Q2 FY27",
                    [old,X],dict(operator=op,unresolved=[],targets=[
                        target(f,requested_unit="%") for f in (old,X)]))
            self.assertEqual((Decimal(r["value"]),r["unit"]),(-20,"%"))

    def test_ordinary_percent_conversion_blocked(self):
        self.assertFalse(run(Q,[X],request(target(X,requested_unit="%")))["records"])
