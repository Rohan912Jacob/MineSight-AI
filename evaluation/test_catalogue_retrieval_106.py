"""Synthetic retrieval checks. No model, live index or external dependency."""
import unittest
from src.catalogue_retrieval import EvidenceIndex, Scope

DOCS = {"a": dict(company="Test Metals", financial_year=2031),
        "b": dict(company="Test Metals", financial_year=2030),
        "c": dict(company="Example Resources", financial_year=2031)}


def row(name, text, page=1, **extra):
    return dict(filename=name, text=text, page_number=page, content_type="text", **extra)


ROWS = [row("a", "São Vale production rose after pump repairs.", 4),
        row("a", "North production fell after flooding.", 5),
        row("b", "São Vale production fell due to flooding.", 2),
        row("c", "North production improved following repairs.", 6)]
A = Scope("Test Metals", report_year=2031)
C = Scope("Example Resources")


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.index = EvidenceIndex(ROWS, DOCS)

    def test_document_year(self):
        self.assertEqual(self.index.search("flooding", [A])["sources"][0]["index"], 1)

    def test_unfamiliar_company(self):
        self.assertEqual(self.index.search("production", [C])["sources"][0]["filename"], "c")

    def test_phrases(self):
        s = Scope("test metals", phrases=("sao vale", "pump repairs"))
        self.assertEqual(self.index.search("production", [s])["sources"][0]["page_number"], 4)

    def test_no_stitching(self):
        s = Scope("Test Metals", report_year=2031, phrases=("São Vale", "flooding"))
        self.assertEqual(self.index.search("production", [s])["status"], "missing")

    def test_partial(self):
        r = self.index.search("pump repairs", [A, Scope("Absent")])
        self.assertEqual((r["status"], r["missing_scopes"]), ("partial", [1]))
        self.assertFalse(r["citation_ids"][1])

    def test_balanced(self):
        r = self.index.search("production", [A, C])
        self.assertEqual(r["citation_ids"], [[1, 3], [2]])
        self.assertEqual([s["rank"] for s in r["sources"]], [1, 2, 3])

    def test_invalid_sources(self):
        idx = EvidenceIndex([row("a", "ore", company="Wrong"), row("x", "ore"), row("a", "ore", 0)], DOCS)
        self.assertEqual(idx.excluded, [0, 1, 2])

    def test_deduplicate(self):
        idx = EvidenceIndex(ROWS + [ROWS[0]], DOCS)
        r = idx.search("pump", [A, A])
        self.assertEqual(r["citation_ids"], [[1], [1]])
        self.assertEqual(r["sources"][0]["text"], ROWS[0]["text"])

    def test_semantic_filter(self):
        r = self.index.search("pump", [A], semantic_scores=[0.1,0.5,0.8,1])
        self.assertEqual([h["index"] for h in r["sources"]], [0])
        for scores in ([1], [1,2,3,float("nan")]):
            with self.assertRaises(ValueError):
                self.index.search("pump", [A], semantic_scores=scores)

    def test_no_match(self):
        for q in ("unobtainium", "What did Test Metals do in 2031?"):
            self.assertEqual(self.index.search(q, [A])["sources"], [])

    def test_table(self):
        idx = EvidenceIndex([dict(ROWS[0], content_type="table"), *ROWS], DOCS)
        s = Scope("Test Metals", filename="a", content_type="table")
        self.assertEqual(idx.search("production", [s])["sources"][0]["index"], 0)
