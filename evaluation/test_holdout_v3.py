import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from evaluation import evaluate_holdout_v3 as h


class HoldoutTests(unittest.TestCase):
    def setUp(self):
        self.cases = h.read_bank()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "graded.csv"

    def test_bank(self):
        self.assertEqual(len(self.cases), 50)
        self.assertEqual(sum(bool(c["setup"]) for c in self.cases), 6)
        self.assertEqual(sum(c["quantitative"] for c in self.cases), 31)

    def test_digest(self):
        (self.folder / h.BANK.name).write_text("[]")
        with self.assertRaisesRegex(ValueError, "changed"):
            h.read_bank(self.folder)

    def test_no_key(self):
        for case in self.cases:
            public = h.public_case(case)
            self.assertEqual(public["expected"], "")
            self.assertNotIn("review_note", public)
            self.assertNotIn("quantitative", public)

    def mock_run(self):
        def fake(c, resources):
            if c["id"] == 3001:
                raise ValueError("fixture")
            return dict(c, answer="sample", route="sqlite")
        m = dict(status="complete", bank_sha256=h.DIGEST, attempted=0, errors=[])
        with patch("builtins.print"):
            h.collect(self.cases, self.folder, fake, None, m)
        for name in ("review.csv", "evidence.jsonl"):
            m[name] = h.digest(self.folder / name)
        h.save(self.folder / "manifest.json", m)
        with (self.folder / "review.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        for row in rows:
            if not row["error"]:
                row.update(correct="yes", citations_supported="yes", unsupported_claim="no",
                           numerical_correct=row["numerical_correct"] or "yes", notes="fixture")
        return rows

    def score(self, rows):
        with self.path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        with patch("builtins.print"):
            return h.review(self.cases, self.path)

    def test_error_in_denominator(self):
        totals = self.score(self.mock_run())
        self.assertEqual((totals["correct"], totals["errors"], totals["numerical"]), (49, 1, 30))

    def test_missing_grade(self):
        rows = self.mock_run()
        rows[1]["correct"] = ""
        with self.assertRaises(ValueError):
            self.score(rows)

    def test_changed_answer(self):
        rows = self.mock_run()
        rows[1]["answer"] = "changed"
        with self.assertRaises(ValueError):
            self.score(rows)

    def test_missing_row(self):
        with self.assertRaises(ValueError):
            self.score(self.mock_run()[:-1])

    def test_exclusions(self):
        rows = self.mock_run()
        rows[2]["citations_supported"] = "na"
        rows[3].update(unsupported_claim="yes", correct="no", citations_supported="no")
        t = self.score(rows)
        self.assertEqual((t["applicable"], t["cited"], t["unsupported"]), (48, 47, 1))

    def test_blind_executor(self):
        for c in self.cases:
            public = h.public_case(c)
            self.assertEqual(public["category"], "general")
            self.assertEqual(public["question"], c["question"])
            self.assertEqual(public["setup"], c["setup"])

    def test_changed_raw_evidence(self):
        rows = self.mock_run()
        (self.folder / "evidence.jsonl").write_text("changed")
        with self.assertRaisesRegex(ValueError, "Original run changed"):
            self.score(rows)

    def test_repeat_blocked(self):
        d = self.folder / "data/processed/evaluations/holdout_v3/previous"
        d.mkdir(parents=True)
        h.save(d / "manifest.json", dict(status="complete", bank_sha256=h.DIGEST))
        with patch.object(h, "ROOT", self.folder), self.assertRaises(SystemExit):
            h.full(self.cases)
