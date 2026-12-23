import unittest
from unittest.mock import Mock
import numpy as np

from src.evidence_search import search, neighbours
from src.answer_checks import REFUSAL, issue, checked_generate


def row(text, n, page=1, file="a", kind="text"):
    return dict(text=text, chunk_number=n, filename=file,
                content_type=kind, page_number=page)


class EvidenceTests(unittest.TestCase):
    def test_lexical_rescue(self):
        rows = [row("Unrelated ore output", i, i+1) for i in range(32)]
        rows.append(row("Atlas Ridge conveyor fed underground ore.", 1, 40))
        model = Mock()
        model.encode.return_value = np.array([1., 0.])
        vectors = np.array([[1., 0.]] * 32 + [[0., 1.]])
        hits = search("How did the Atlas Ridge conveyor work?", model, vectors, rows)
        self.assertEqual(hits[0]["index"], 32)
        self.assertEqual(hits[0]["score"], 0.0)
        self.assertEqual([x["rank"] for x in hits], list(range(1,6)))
        self.assertEqual(len({x["index"] for x in hits}), 5)
        model.encode.assert_called_once()

    def test_footnote(self):
        rows = [row("Copper consolidated basis table", 3),
                row("Ownership footnote for the table", 4)]
        model = Mock()
        model.encode.return_value = np.array([1., 0.])
        hits = search("Copper consolidated basis", model, np.eye(2), rows, 1)
        self.assertIn("Ownership footnote", hits[0]["text"])
        self.assertEqual(rows[0]["text"], "Copper consolidated basis table")

    def test_boundaries(self):
        rows = [row("a",1), row("b",2,page=2), row("c",2,file="b"),
                row("d",2,kind="table"),row("e",4)]
        self.assertFalse(neighbours(rows))

    def test_references(self):
        hits = [row("1,250 tonnes.", 1), row("45 tonnes", 2)]
        self.assertIsNone(issue("1250 tonnes [1]", hits, "output"))
        for text in ("45 tonnes [1]", "1250 tonnes [0]", "1250 tonnes", "45 tonnes [3]"):
            self.assertTrue(issue(text, hits, "output"))
        self.assertIsNone(issue(REFUSAL, hits, "output"))

    def test_estimate(self):
        hits = [row("We estimate capex at $8 billion", 1)]
        self.assertTrue(issue("It is spending $8 billion [1]", hits, "spending"))
        self.assertIsNone(issue("Estimated capex is $8 billion [1]", hits, "spending"))

    def test_retry_limit(self):
        generate = Mock(side_effect=[dict(answer="Wrong [8]", input_tokens=2,
            output_tokens=3, response_time=1) for _ in range(2)])
        out = checked_generate(generate, "prompt", "system", [row("Text",1)], "query")
        self.assertEqual(out["answer"], REFUSAL)
        self.assertEqual(out["input_tokens"], 4)
        self.assertEqual(out["finish_reason"], "validation_failed")
        self.assertEqual(generate.call_count, 2)
