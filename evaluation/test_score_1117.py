import json
import unittest
from hashlib import sha256

from evaluation.score_review_1117 import score, ratio


class Review(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(page=1, table=1, row=2, column=4, metric="unknown",
                 operation_link={"method": "row_name"}),
            dict(page=2, table=2, row=2, column=4, metric="sales",
                 section_context={"operation_candidate": "Example"}),
        ]
        self.grades = [dict(op="correct", cell="incorrect", notes="Missing metric"),
                       dict(op="pending", cell="pending", notes="")]

    def run_score(self, digest=None):
        raw = json.dumps(dict(status="unverified", rows=self.rows)).encode()
        return score(raw, json.dumps(dict(run=digest or sha256(raw).hexdigest(),
                                          grades=self.grades)).encode())

    def test_partial(self):
        r = self.run_score()
        self.assertEqual(r["pending_ids"], [2])
        self.assertEqual(r["cell_errors"], [1])
        self.assertEqual(r["operation_errors"], [])
        self.assertEqual(r["items"][0]["notes"], "Missing metric")
        self.assertEqual(ratio(r["counts"]["cell"]), "0/1")
        self.assertEqual(ratio(r["counts"]["op"]), "1/1")
        self.assertEqual(ratio(r["groups"]["method"]["explicit"]["cell"]), "ungraded")
        self.assertEqual(r["groups"]["metric"]["unknown"]["cell"]["incorrect"], 1)

    def test_complete(self):
        self.grades[1].update(op="correct", cell="correct")
        r = self.run_score()
        self.assertEqual(r["pending_ids"], [])
        self.assertEqual(ratio(r["counts"]["cell"]), "1/2")

    def test_independent(self):
        self.grades[1]["op"] = "incorrect"
        r = self.run_score()
        self.assertEqual(r["operation_errors"], [2])
        self.assertEqual(r["pending_ids"], [2])
        self.assertEqual(r["counts"]["op"]["reviewed"], 2)

    def test_digest(self):
        self.assertRaises(ValueError, self.run_score, "different")

    def test_duplicate(self):
        self.rows[1] = self.rows[0]
        self.assertRaises(ValueError, self.run_score)

    def test_missing(self):
        self.grades.pop()
        self.assertRaises(ValueError, self.run_score)

    def test_bad_grades(self):
        for change in (dict(op="yes"), dict(cell="correct"), dict(notes=None)):
            with self.subTest(change=change):
                self.grades[1] = dict(op="pending", cell="pending", notes="")
                self.grades[1].update(change)
                self.assertRaises(ValueError, self.run_score)

    def test_conflicting_links(self):
        self.rows[0]["section_context"] = {"operation_candidate": "Other"}
        self.assertRaises(ValueError, self.run_score)
