"""Offline contract checks for a proposed interpretation. No inference or database."""
import json
import unittest
from unittest.mock import Mock

from src.data_catalogue import build_catalogue
from src.catalogue_intent import inspect_intent, interpret, SCHEMA


def row(company, product, site, **changes):
    data = dict(company=company, product=product, operation=site, metric="production",
                basis="interest", period="Q2 FY27", unit="t", filename=company+".pdf",
                amount="87654", evidence="hidden evidence", origin="fixture", page=2)
    return dict(data, **changes)


A = row("Delta Metals", "Tin", "North")
B = row("Sample Resources", "Lead", "South")
C = build_catalogue([B, A])


def target(source=A, **changes):
    keys = ("company", "product", "operation", "metric", "period", "basis")
    return dict({k: source[k] for k in keys}, requested_unit=None) | changes


def request(*targets, action="lookup", unresolved=None):
    return dict(action=action, targets=list(targets), unresolved=unresolved or [])


class IntentTests(unittest.TestCase):
    def test_pairing(self):
        for pair in ((A, B), (B, A)):
            p = request(*(target(x) for x in pair), action="comparison")
            result = inspect_intent(p, C)
            self.assertEqual(result["status"], "matched")
            self.assertEqual(result["targets"][0]["target"]["company"], pair[0]["company"])

    def test_wrong_relationship(self):
        result = inspect_intent(request(target(product="Lead", operation="South")), C)
        self.assertEqual(result["status"], "missing")
        self.assertFalse(result["targets"][0]["unknown_fields"])

    def test_output_unit(self):
        result = inspect_intent(request(target(requested_unit="kt")), C)["targets"][0]
        self.assertEqual(result["source_units"], ["t"])
        self.assertEqual(result["target"]["requested_unit"], "kt")

    def test_unseen_period(self):
        result = inspect_intent(request(target(period="FY27")), C)
        self.assertEqual(result["status"], "missing")
        self.assertEqual(result["targets"][0]["unknown_fields"], ["period"])

    def test_basis(self):
        cat = build_catalogue([A, dict(A, basis="full")])
        result = inspect_intent(request(target(basis=None)), cat)
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["targets"][0]["differing_fields"], ["basis"])

    def test_missing_year(self):
        self.assertEqual(inspect_intent(request(target(period=None)), C)["status"], "review")

    def test_conflicts(self):
        cat = build_catalogue([A, dict(A, amount="1")])
        self.assertEqual(inspect_intent(request(target()), cat)["status"], "conflict")

    def test_incomplete(self):
        for p in [request(target(), action="comparison"), request(target(), target()),
                  request(target(), unresolved=["uncertain scope"]), request()]:
            self.assertEqual(inspect_intent(p, C)["status"], "review")

    def test_fallback(self):
        for action in ("explanation", "follow_up", "other"):
            self.assertEqual(inspect_intent(request(action=action), C)["status"], "defer")

    def test_invented_value_rejected(self):
        for p in [request(target(amount=123)), request(target(period=2027)), request({})]:
            with self.assertRaises(ValueError):
                inspect_intent(p, C)

    def test_prompt_and_schema(self):
        fake = Mock(return_value={"answer": json.dumps(request(target())), "input_tokens": 123})
        result = interpret("What was North's tin production?", C, generate=fake)
        fake.assert_called_once()
        args = fake.call_args.kwargs
        self.assertEqual(args["response_format"], SCHEMA)
        self.assertIn("Q2 FY27", args["prompt"])
        self.assertNotIn("87654", args["prompt"])
        self.assertNotIn("hidden evidence", args["prompt"])
        self.assertEqual(result["usage"]["input_tokens"], 123)

    def test_truncation(self):
        with self.assertRaises(ValueError):
            interpret("Tin?", C, generate=Mock(return_value={"finish_reason": "length"}))
