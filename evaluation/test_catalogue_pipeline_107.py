"""Local command checks. No model or database access."""
import json
import unittest
from unittest.mock import Mock, patch

from evaluation.test_catalogue_intent_103 import A, C, request, target
from evaluation.test_catalogue_retrieval_106 import ROWS, DOCS
from src.catalogue_pipeline import command
from src.data_catalogue import build_catalogue


class Chat(unittest.TestCase):
    def setUp(self):
        self.docs = {A["filename"]: A}
        loader = patch("src.catalogue_pipeline.load_catalogue", return_value=C)
        self.load = loader.start()
        self.addCleanup(loader.stop)
        self.model = Mock(return_value=dict(answer=json.dumps(request(target())),
                                            input_tokens=24, output_tokens=12))

    def ask(self, text, names=("Delta Metals",)):
        return command(text, [], self.docs, lambda *_: names, generate=self.model)

    def test_ordinary(self):
        for text in ("", "Delta Metals output", "/other", "/lookupmore"):
            self.assertIsNone(self.ask(text))
        self.load.assert_not_called()
        self.model.assert_not_called()

    def test_lookup(self):
        r = self.ask("/lookup Delta Metals North tin production Q2 FY27")
        self.assertIn("87654 t", r["answer"])
        self.assertIn("p. 2", r["answer"])
        self.assertEqual(r["input_tokens"], 24)
        self.load.assert_called_once_with(metadata=[], reports=self.docs)
        self.model.assert_called_once()
        json.dumps(r)

    def test_interval(self):
        f = dict(A, metric="guidance", amount="10", upper_bound="16")
        self.load.return_value = build_catalogue([f])
        self.model.return_value["answer"] = json.dumps(
            dict(operator="midpoint", targets=[target(f)], unresolved=[]))
        result = self.ask("/calc Delta Metals North tin guidance midpoint Q2 FY27")
        self.assertIn("13 t", result["answer"])
        self.assertIn("(10 + 16) / 2", result["answer"])

    def test_missing_company(self):
        self.assertEqual(self.ask("/lookup tin", [])["route"], "clarification")
        self.assertEqual(self.ask("/calc", [])["route"], "clarification")
        self.model.assert_not_called()

    def test_stale(self):
        self.load.side_effect = ValueError("stale")
        self.assertEqual(self.ask("/lookup Delta Metals")["route"], "unsupported")
        self.model.assert_not_called()

    def test_wrong_report(self):
        self.docs = {"other.pdf": A}
        self.assertNotIn("87654", self.ask("/lookup Delta Metals")["answer"])

    def test_bad_json(self):
        self.model.return_value["answer"] = "guess"
        self.assertEqual(self.ask("/lookup Delta Metals")["route"], "clarification")
        self.model.assert_called_once()

    def test_missing_period(self):
        self.model.return_value["answer"] = json.dumps(request(target(period="Q2 FY40")))
        self.assertEqual(self.ask("/lookup Delta Metals Q2 FY40")["catalogue_status"], "missing")

    def test_sources(self):
        r = command("/sources Test Metals flooding", ROWS, DOCS,
                    lambda *_: ["Test Metals"], generate=self.model)
        self.assertEqual({s["page_number"] for s in r["sources"]}, {2, 5})
        self.model.assert_not_called()
        self.load.assert_not_called()
