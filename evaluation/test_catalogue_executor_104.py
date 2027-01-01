"""Synthetic checks. No local reports or language model needed."""
import json
import unittest
from unittest.mock import Mock
from src.catalogue_executor import execute_request, run_question
from src.data_catalogue import build_catalogue
from evaluation.test_catalogue_intent_103 import A, B, C, target, request


class Execution(unittest.TestCase):
    def test_bridge(self):
        parsed = request(target(B, requested_unit="kt"), target(A), action="comparison")
        fake = Mock(return_value={"answer": json.dumps(parsed), "input_tokens": 10})
        result = run_question("Compare both sites in Q2 FY27", C, generate=fake)
        fake.assert_called_once()
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["usage"]["input_tokens"], 10)
        self.assertEqual([r["company"] for r in result["records"]], [B["company"], A["company"]])
        self.assertEqual(result["records"][0]["value"], "87.654")
        self.assertEqual(result["records"][0]["sources"][0]["page"], 2)
        self.assertIn("display unit", result["warnings"][0])
        json.dumps(result)

    def test_guidance(self):
        f = dict(A, metric="guidance", unit="Mt", amount="1.15", upper_bound="1.25")
        result = execute_request(request(target(f, requested_unit="t")), build_catalogue([f]))
        row, = result["records"]
        self.assertEqual((row["value"], row["high"]), ("1150000", "1250000"))
        self.assertEqual((row["amount"], row["unit"]), ("1.15", "Mt"))

    def test_no_partial_comparison(self):
        result = execute_request(request(target(A), target(B, period="FY28"), action="comparison"), C)
        self.assertEqual(result["status"], "missing")
        self.assertEqual(result["records"], [])

    def test_no_default_site(self):
        result = execute_request(request(target(operation=None)), C)
        self.assertEqual(result["status"], "clarification")
        self.assertFalse(result["records"])

    def test_unknown_basis(self):
        cat = build_catalogue([A, dict(A, basis="full")])
        result = execute_request(request(target(basis=None)), cat)
        self.assertIn("basis", result["issues"][0])
        self.assertFalse(result["records"])

    def test_conflict(self):
        cat = build_catalogue([A, dict(A, amount="0")])
        self.assertEqual(execute_request(request(target()), cat)["status"], "conflict")

    def test_growth(self):
        f = dict(A, metric="growth", unit="%", amount="-2")
        cat = build_catalogue([f])
        self.assertEqual(execute_request(request(target(f)), cat)["records"][0]["value"], "-2")
        self.assertFalse(execute_request(request(target(f, requested_unit="Mt")), cat)["records"])

    def test_postpone(self):
        for action in ("ranking", "calculation", "follow_up", "explanation"):
            self.assertEqual(execute_request(request(target(), action=action), C)["status"], "defer")

    def test_no_silent_exclusions(self):
        result = execute_request(request(target(), unresolved=["excluding one site"]), C)
        self.assertEqual(result["records"], [])

    def test_distinct_reports(self):
        cat = build_catalogue([A, dict(A, filename="second.pdf")])
        result = execute_request(request(target()), cat)
        self.assertEqual(result["status"], "clarification")
        self.assertIn("filename", result["issues"][0])
