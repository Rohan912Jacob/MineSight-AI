"""Controlled interpretations exercise the scorer without loading Ollama."""
import json
import unittest
from unittest.mock import Mock
from evaluation.check_transfer_108 import CASES, ROWS, build_catalogue, evaluate, score


class Transfer(unittest.TestCase):
    def sample(self, i):
        case = CASES[i]
        _, op, pages, _, unit = case
        targets = []
        for page in pages or [1]:
            row = ROWS[page-1]
            target = {k: row[k] for k in ("company", "operation", "basis", "product", "period", "metric")}
            if op in ("clarification", "missing"):
                target["period"] = None if op == "clarification" else "FY39"
            targets.append(dict(target, requested_unit=None if unit == "%" else unit))
        payload = dict(targets=targets, unresolved=[])
        if op in ("difference", "midpoint", "percent_change"):
            payload["operator"] = op
        else:
            payload["action"] = "comparison" if op == "comparison" else "lookup"
        fake = Mock(return_value=dict(answer=json.dumps(payload)))
        result = evaluate(case, build_catalogue(ROWS), fake)
        fake.assert_called_once()
        prompt = json.loads(fake.call_args.kwargs["prompt"])
        self.assertEqual(set(prompt), {"question", "vocabulary"})
        self.assertEqual(prompt["question"], case[0])
        self.assertNotIn("amount", prompt["vocabulary"])
        return result

    def test_contracts(self):
        for i, case in enumerate(CASES):
            with self.subTest(case=i+1):
                self.assertTrue(score(case, self.sample(i)))

    def test_wrong_basis(self):
        r = self.sample(0)
        r["records"][0]["basis"] = "reported"
        self.assertFalse(score(CASES[0], r))

    def test_wrong_unit(self):
        r = self.sample(0)
        r["records"][0]["display_unit"] = "kt"
        self.assertFalse(score(CASES[0], r))

    def test_swapped(self):
        r = self.sample(2)
        r["records"].reverse()
        self.assertFalse(score(CASES[2], r))

    def test_wrong_sign(self):
        r = self.sample(4)
        r["value"] = "6"
        self.assertFalse(score(CASES[4], r))

    def test_unwanted_answer(self):
        self.assertFalse(score(CASES[6], self.sample(0)))
