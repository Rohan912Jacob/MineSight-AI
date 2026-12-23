import csv
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from evaluation import evaluate_holdout as h


class TestHoldout(unittest.TestCase):
    def setUp(self):
        with redirect_stdout(io.StringIO()):
            self.cases = h.load()

    def test_disallow_overlap(self):
        with self.assertRaises(ValueError):
            h.validate(self.cases, [{"question": self.cases[0]["question"].upper()}])

    def test_disallow_duplicate(self):
        self.cases[1]["question"] = self.cases[0]["question"]
        with self.assertRaises(ValueError):
            h.validate(self.cases, [])

    def test_no_live_calls(self):
        calls = []
        def ask(q, model, vectors, rows, docs):
            calls.append(q)
            return dict(answer="Synthetic", sources=[], finish_reason="metadata_lookup")
        modules = {"src."+k: Mock() for k in ["company_search","conversation_memory",
                   "embeddings","index_manager","ollama_manager","llm"]}
        modules["src.company_search"].ask = ask
        modules["src.company_search"].catalogue.return_value = {
            name:dict(company=name,financial_year=2025) for name in ["BHP","Rio Tinto"]}
        modules["src.index_manager"].load_combined_index.return_value = (Mock(shape=(244,384)),[])
        modules["src.llm"].MODEL_NAME = "mock"
        modules["src.conversation_memory"].resolve_query.side_effect = lambda q,hist:q
        with TemporaryDirectory() as temp, patch.dict(sys.modules,modules), patch.object(
                h.base,"OUT",Path(temp)), patch.object(sys,"argv",["test","--full"]), redirect_stdout(io.StringIO()):
            h.main()
            self.assertEqual(calls,[q for c in self.cases for q in (c["setup"],c["question"]) if q])
            folder = next((Path(temp)/"holdout_v1").iterdir())
            self.assertEqual(len((folder/"evidence.jsonl").read_text(encoding="utf-8").splitlines()),32)
            self.assertEqual(json.loads((folder/"manifest.json").read_text())["bank_sha256"],h.VERSION)
            path = folder/"review.csv"
            with self.assertRaises(ValueError):
                h.grade(path,self.cases)
            with path.open(encoding="utf-8-sig",newline="") as f:
                data=list(csv.DictReader(f))
            with path.open("w",encoding="utf-8-sig",newline="") as f:
                w=csv.DictWriter(f,fieldnames=data[0])
                w.writeheader()
                w.writerows(dict(r,correct="no") for r in data)
            h.grade(path,self.cases)
