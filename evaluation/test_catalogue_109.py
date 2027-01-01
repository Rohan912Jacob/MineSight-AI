"""Check interpretation boundaries without model calls."""
import json
import unittest
from unittest.mock import Mock

from evaluation.test_catalogue_intent_103 import C, request, target
from src.catalogue_executor import run_question
from src.catalogue_intent import SCHEMA, prepare
from src.catalogue_math import SCHEMA as MATH


class Interpretation(unittest.TestCase):
    def ask(self, question, payload):
        fake = Mock(return_value={"answer": json.dumps(payload)})
        return run_question(question, C, generate=fake)

    def test_missing_year(self):
        r = self.ask("North tin production?", request(target()))
        self.assertEqual(r["status"], "clarification")
        self.assertFalse(r["records"])

    def test_units(self):
        for unit, expected in [("tonnes", "t"), ("kilotonnes", "kt"), ("million tonnes", "Mt")]:
            r = self.ask("North tin Q2 FY27 in " + unit, request(target(requested_unit=unit)))
            self.assertEqual(r["records"][0]["display_unit"], expected)

    def test_constraints_retained(self):
        r = self.ask("North tin Q2 FY27 excluding external feed",
                     request(target(), unresolved=["exclusion"]))
        self.assertFalse(r["records"])
        self.assertIn("exclusion", r["issues"])

    def test_explicit_year_replaced(self):
        r = self.ask("North tin Q2 FY28", request(target()))
        self.assertFalse(r["records"])

    def test_unknown_explicit_year(self):
        r = self.ask("North tin Q2 FY28", request(target(period="Q2 FY28")))
        self.assertEqual(r["status"], "missing")

    def test_bad_change(self):
        p = dict(operator="percent_change", targets=[target(period="Tin"), target()], unresolved=[])
        self.assertTrue(prepare("Tin change from Q2 FY26 to Q2 FY27", p)["unresolved"])

    def test_schema(self):
        for schema in (SCHEMA, MATH):
            codes = schema["properties"]["unresolved"]["items"]["enum"]
            self.assertIn("ambiguous_reference", codes)
            self.assertNotIn("missing_data", codes)
