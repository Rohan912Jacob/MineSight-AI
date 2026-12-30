"""Small offline fixtures for the separate regression writer."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from evaluation import regression_970 as reg


class Regression(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cases = reg.v3.read_bank()[:2]
        self.old = self.root / "holdout_v3" / "original"
        self.old.mkdir(parents=True)
        m = dict(bank_sha256=reg.v3.DIGEST, status="complete", attempted=0, errors=[], router="8.18")
        with patch("builtins.print"):
            reg.v3.collect(self.cases, self.old, lambda c, _: dict(c, answer="old", route="direct"), None, m)
        for name in ("review.csv", "evidence.jsonl"):
            m[name] = reg.v3.digest(self.old / name)
        reg.v3.save(self.old / "manifest.json", m)

    def test_isolated_replay(self):
        def fake(c, resources):
            if c["id"] == 3002:
                raise ValueError("synthetic error")
            return dict(c, answer="new", route="sqlite")
        out = self.root / "regression_970"
        with patch.object(reg, "BASE", self.root), patch.object(reg, "OUT", out), patch("builtins.print"):
            folder, m, rows = reg.baseline(self.cases)
            self.assertEqual(reg.run(self.cases, folder, rows, fake, None, {}), 1)
            self.assertEqual(reg.baseline(self.cases)[1], m)
        new, = out.iterdir()
        manifest, output = reg.checked_run(new, self.cases)
        self.assertEqual(manifest["errors"], [3002])
        self.assertEqual(output[0]["correct"], "")
        self.assertEqual(output[1]["correct"], "no")
        self.assertEqual(reg.read(new / "graded.csv"), output)
        self.assertEqual(reg.read(new / "comparison.csv")[0]["answer_after"], "new")
        self.assertFalse((folder / "graded.csv").exists())

    def test_tampered_source(self):
        (self.old / "evidence.jsonl").write_text("edited", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Changed original"):
            reg.checked_run(self.old, self.cases)

    def test_unpaired(self):
        with self.assertRaisesRegex(ValueError, "Unpaired"):
            reg.comparison(self.root, [{"id": "1"}], [{"id": "2"}])
