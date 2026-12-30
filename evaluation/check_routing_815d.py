"""Offline conversation tests. No inference, indexing or network calls."""
import unittest
from src.conversation_state import ConversationState, resolve_conversation, update_clarification_state

DOCS = {name: {"company": name} for name in ("BHP", "Rio Tinto", "Fortescue")}
COPPER = "How much copper did BHP report from Copper South Australia in FY25 in kt?"
SHIP = "Give Fortescue's Q4 FY25 group iron ore shipments on a 100% basis."


class Followups(unittest.TestCase):
    def follow(self, old, query, reply=None):
        state = ConversationState()
        messages = []
        if old:
            result = reply or {"answer": "Recorded"}
            messages.append(dict(role="assistant", resolved_query=old, result=result,
                                 content=result["answer"]))
            update_clarification_state(state, old, result)
        return resolve_conversation(query, messages, DOCS, state)

    def test_june(self):
        self.assertEqual(self.follow(COPPER, "And for the June quarter alone, still in kt?"),
                         "What was BHP's copper production at Copper South Australia in Q4 FY25 in kt?")

    def test_operation(self):
        q = self.follow("What was BHP's FY25 copper production at Pampa Norte?",
                        "Now give the same year's figure for Carajás alone.")
        self.assertEqual(q, "What was BHP's copper production at Carajás in FY25?")

    def test_ranking(self):
        q = self.follow("Among the indexed companies, which produced the most copper?",
                        "Use the annual 2025 figures and show the leader.",
                        {"answer": "Which reporting period should I use for the ranking?"})
        self.assertEqual(q, "Among the indexed companies which produced the most copper in 2025?")

    def test_share(self):
        q = self.follow(SHIP, "Keep Q4 FY25 but switch to Fortescue's own share.")
        self.assertEqual(q, "What was Fortescue's share of iron ore shipments in Q4 FY25?")

    def test_reverse(self):
        q = self.follow("Fortescue Q4 FY25 shipments attributable share in kt", "Use the 100% basis")
        self.assertEqual(q, "What were Fortescue's group iron ore shipments on a 100% basis in Q4 FY25 in kt?")

    def test_conflict(self):
        q = "Keep Q4 FY24 but switch to Fortescue's own share."
        self.assertEqual(self.follow(SHIP, q), q)

    def test_sequence(self):
        q = self.follow(COPPER, "And Q4?")
        q = self.follow(q, "And Antamina?")
        self.assertEqual(self.follow(q, "And the full year in Mt?"),
                         "What was BHP's copper production at Antamina in FY25 in Mt?")

    def test_company(self):
        q = self.follow(COPPER, "What about Rio Tinto?")
        self.assertIn("Rio Tinto", q)
        self.assertIn("kt", q)
        self.assertNotIn("South Australia", q)

    def test_topic(self):
        q = "How much is BHP spending on Jansen Stage 1?"
        self.assertEqual(self.follow(COPPER, q), q)
        self.assertEqual(self.follow("Who produced the most copper?", q,
                         {"answer": "Which reporting period should I use?"}), q)

    def test_empty(self):
        q = "And for the June quarter alone?"
        self.assertEqual(self.follow(None, q), q)

    def test_mixed(self):
        q = "And for the June quarter alone?"
        self.assertEqual(self.follow("Compare BHP and Rio Tinto copper production in 2025", q), q)

    def test_ambiguous(self):
        old = "Which company had the highest copper production?"
        self.assertEqual(self.follow(old, "yes", {"answer": "Which reporting period?"}), old)


if __name__ == "__main__":
    unittest.main()
