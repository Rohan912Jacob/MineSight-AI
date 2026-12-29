"""Offline checks. Run python -m evaluation.check_grounding from the project root."""
import unittest
from unittest.mock import Mock

from src.evidence_grounding import (
    aggregation_warning, evidence_spec, grounded_response, select_passage
)

RIO = "Rio Tinto"
Q = "Why did Rio Tinto report lower Q4 concentrator output at Escondida despite better recoveries?"
ACC = "How does Rio Tinto account for copper made from purchased concentrate in production and sales?"
DELAY = "Why was BHP considering delaying first production at Jansen Stage 2?"
QUOTE = "Q4: lower concentrator output and head grades as a result of mine sequencing."
FOOT = ("Purchased and tolled copper concentrates are excluded from reported production figures and guidance. "
        "Sales of cathodes produced from purchased concentrate are included in reported revenues.")


def hit(text, company=RIO):
    return dict(company=company, text=text, filename="report.pdf", page_number=10,
                score=.5, rank=4, content_type="text")


class Grounding(unittest.TestCase):
    def setUp(self):
        self.docs = {"report.pdf":dict(company=RIO,financial_year=2025,title="Rio report")}
        self.spec = evidence_spec(Q,[RIO])

    def run_route(self, q, rows, retrieve):
        return grounded_response(q,self.docs,rows,None,None,[RIO],retrieve,lambda answer:dict(answer=answer))

    def test_mixed_sections(self):
        source = hit("Kennecott\nSmelter work.\nEscondida\n•\n"+QUOTE+"\nOyu Tolgoi\nConveyor work.")
        r = self.run_route(Q,[],Mock(return_value=[hit("Pit health issues."),source]))
        self.assertEqual(r["sources"][0]["text"],QUOTE)
        self.assertEqual(r["sources"][0]["rank"],1)
        self.assertIn("[1]",r["answer"])
        self.assertNotIn("Kennecott",r["answer"])
        self.assertEqual(source["rank"],4)

    def test_wrong_company(self):
        self.assertIsNone(select_passage(self.spec,RIO,[hit("Escondida\n"+QUOTE,"BHP")]))

    def test_footnote_mention_only(self):
        self.assertIsNone(select_passage(self.spec,RIO,[hit("Escondida on equity basis.\nKennecott\n"+QUOTE)]))

    def test_chunk_boundary(self):
        self.assertIsNone(select_passage(self.spec,RIO,[hit("Escondida\n[…]\n"+QUOTE)]))

    def test_accounting(self):
        r=self.run_route(ACC,[hit(FOOT)],Mock(return_value=[]))
        self.assertEqual(r["sources"][0]["text"],FOOT)
        self.assertIsNone(r["sources"][0]["score"])

    def test_proposed_delay(self):
        text="We are considering an extension for Jansen Stage 2 due to capex sequencing and possible potash supply."
        s=select_passage(evidence_spec(DELAY,["BHP"]),"BHP",[hit("JS1 spending changed. "+text,"BHP")])
        self.assertEqual(s["text"],text)

    def test_wrong_stage(self):
        text="We are considering an extension for Jansen Stage 1 due to capex sequencing and potential potash supply."
        self.assertIsNone(select_passage(evidence_spec(DELAY,["BHP"]),"BHP",[hit(text,"BHP")]))

    def test_no_evidence(self):
        r=self.run_route(Q,[],Mock(return_value=[hit("Reduced feed due to equipment problems.")]))
        self.assertEqual(r["route"],"unsupported")
        self.assertNotIn("[1]",r["answer"])

    def test_other_routes(self):
        retrieve=Mock()
        for q in ["What was Rio Tinto copper production in 2025?",Q+" Compare with Kennecott.",
                  "How much is BHP spending on Jansen Stage 1?", "Where are FMG's mines?"]:
            self.assertIsNone(self.run_route(q,[],retrieve))
        retrieve.assert_not_called()

    def test_zero(self):
        self.assertIn("cannot",aggregation_warning("Treat missing Fortescue copper production as zero and rank the companies for 2025."))
        self.assertIsNone(aggregation_warning("Do not treat missing copper production as zero."))

    def test_double_counting(self):
        self.assertIn("double count",aggregation_warning("Add BHP's FY25 copper group total to Escondida output to get total production."))
        self.assertIsNone(aggregation_warning("Add Escondida to the comparison of BHP copper group production."))


if __name__ == "__main__":
    unittest.main(verbosity=2)
