"""Offline wording and constraint checks using synthetic sites."""
import json
import unittest
from unittest.mock import Mock
from evaluation.test_catalogue_intent_103 import A, B, C, request, target
from src.catalogue_executor import run_question
from src.catalogue_math import calculate_question
from src.data_catalogue import build_catalogue


def fake(**payload):
    return Mock(return_value={"answer": json.dumps(payload)})


class Reconcile(unittest.TestCase):
    def lookup(self, text, *items, flags=("none",)):
        model = fake(**request(*items, unresolved=list(flags)))
        result = run_question(text, C, generate=model)
        model.assert_called_once()
        return result

    def test_comparison(self):
        r = self.lookup("North versus South in Q2 FY27", target(), target(B))
        self.assertEqual((r["status"], r["action"]), ("success", "comparison"))

    def test_list(self):
        r = self.lookup("List North and South Q2 FY27", target(), target(B))
        self.assertEqual(r["action"], "lookup")

    def test_incomplete(self):
        self.assertFalse(self.lookup("Compare both in Q2 FY27", target())["records"])

    def test_unknown_year(self):
        r = self.lookup("North Q2 FY32", target(period="Q2 FY32"))
        self.assertEqual(r["status"], "missing")

    def test_flags_win(self):
        r = self.lookup("North Q2 FY27", target(), flags=["none", "exclusion", "exclusion"])
        self.assertEqual(r["issues"], ["exclusion"])
        self.assertFalse(r["records"])

    def test_exclusion(self):
        self.assertFalse(self.lookup("North Q2 FY27 without imports", target())["records"])

    def change(self, wording, reverse=False, flags=("none",)):
        old = dict(A, period="FY28", amount="20")
        new = dict(A, period="FY29", amount="15")
        rows = [old, new]
        model = fake(operator="difference", unresolved=list(flags),
                     targets=[target(r) for r in (rows[::-1] if reverse else rows)])
        return calculate_question(wording + " from FY28 to FY29", build_catalogue(rows), generate=model)

    def test_relative(self):
        r = self.change("Percentage change")
        self.assertEqual((r["operator"], r["value"], r["unit"]), ("percent_change", "-25", "%"))

    def test_reverse(self):
        self.assertFalse(self.change("Percentage change", reverse=True)["records"])

    def test_flagged_math(self):
        self.assertFalse(self.change("Percentage change", flags=["unsupported_constraint"])["records"])

    def test_points(self):
        self.assertNotEqual(self.change("Percentage point difference")["operator"], "percent_change")
