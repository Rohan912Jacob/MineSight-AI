"""Local evidence checks with synthetic excerpts. No inference."""
import unittest
from unittest.mock import Mock
from src.answer_checks import issue, checked_generate, REFUSAL
from src.evidence_grounding import evidence_spec, select_passage, grounded_response
from src.prompt_builder import build_context


def hit(company, text):
    return dict(company=company, text=text, content_type="text", page_number=3,
                filename="example.pdf", score=0.5)


class Validation(unittest.TestCase):
    hits = [hit("BHP", "Copper output 315.9 kt FY25."),
            hit("Rio Tinto", "Copper production in 2025 was 883 kt.")]

    def test_local(self):
        self.assertIsNotNone(issue("Copper was 883 kt [1]. Output was 315.9 kt [2].", self.hits, ""))

    def test_companies(self):
        self.assertIsNotNone(issue("BHP produced 883 kt [2].", self.hits, ""))

    def test_cited(self):
        self.assertIsNone(issue("BHP reported 315.9 kt. [1] Rio Tinto reported 883 kt [2].", self.hits, ""))

    def test_quarter(self):
        self.assertIsNotNone(issue("BHP reported 315.9 kt in Q4 [1].", self.hits, ""))

    def test_columns(self):
        hits = [hit("Rio Tinto", "Q4 2025 vs Q4 2024 2025 vs 2024 Pilbara iron ore shipments (100% basis) Mt 91.3 +7 % 326.2")]
        for value, ok in [("91.3", False), ("326.2", True)]:
            self.assertEqual(issue(f"Pilbara shipments were {value} Mt [1].", hits, "Annual shipments in 2025?") is None, ok)

    def test_shipment_table(self):
        hits = [hit("Fortescue", "FY25 FY24 Var (%) Q4 FY25 Total ore shipped (Fortescue share) 196.2 191.2 3 54.4")]
        for value, ok in [("196.2", False), ("54.4", True)]:
            answer = f"| Scope | Q4 FY25 | Source |\n|---|---|---|\n| Fortescue share | {value} | [1] |"
            self.assertEqual(issue(answer, hits, "Q4 FY25 shipments?") is None, ok)

    def test_no_hits(self):
        generate = Mock()
        self.assertEqual(checked_generate(generate, "", "", [], "")["answer"], REFUSAL)
        generate.assert_not_called()

    def test_retry(self):
        generate = Mock(side_effect=[dict(answer="An unsupported claim.", response_time=1,
                                          input_tokens=5, output_tokens=3) for _ in range(2)])
        r = checked_generate(generate, "", "", self.hits, "")
        self.assertEqual((r["answer"], r["input_tokens"], r["output_tokens"]), (REFUSAL, 10, 6))

    def test_prompt(self):
        self.assertIn("Company: Rio Tinto", build_context(self.hits))

    def test_accounting(self):
        q = "How does Rio Tinto treat purchased or tolled concentrate in copper production?"
        self.assertEqual(evidence_spec(q, ["Rio Tinto"]), ("accounting", "Rio Tinto"))

    def test_proposal(self):
        self.assertIsNotNone(issue("BHP confirmed a delay [1].", [hit("BHP", "Considering a delay.")], ""))
        self.assertEqual(evidence_spec("Why was BHP considering a change in timing for Jansen Stage 2 in FY25?", ["BHP"])[0], "timing")

    def test_scope(self):
        text = "At Antamina, copper production decreased 17% to 119 kt reflecting lower concentrator throughput and a decline in feed grade."
        spec = evidence_spec("Why did BHP copper production decline at Antamina in FY25?", ["BHP"])
        self.assertIsNotNone(select_passage(spec, "BHP", [hit("BHP", text)]))
        self.assertIsNone(select_passage(spec, "BHP", [hit("Rio Tinto", text)]))
        self.assertIsNone(select_passage(spec, "BHP", [hit("BHP", text.replace("lower", "[…] lower"))]))

    def test_premise(self):
        text = ("Copper South Australia 316 kt -2% Strong underlying performance continued. "
                "Full year production declined marginally due to the significant two-week weather-related power outage in Q2.")
        response = grounded_response("How did the smelter interruption affect BHP Copper South Australia in FY25?",
                    {"example.pdf": dict(company="BHP", financial_year=2025)}, [], None, None,
                    ["BHP"], lambda *args: [hit("BHP", text)], lambda a: dict(answer=a))
        self.assertIn("does not establish", response["answer"])
        self.assertIn("power outage", response["answer"])

    def test_other_year(self):
        self.assertIsNone(evidence_spec("Why did Antamina copper production fall in FY24?", ["BHP"]))


if __name__ == "__main__":
    unittest.main()
