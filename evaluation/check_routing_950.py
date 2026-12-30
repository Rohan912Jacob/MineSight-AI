"""Conversation regression tests using synthetic facts and the real SQL planner."""
import unittest
from src.conversation_state import ConversationState, resolve_conversation
from src.metric_followups import contextual_lookup, lookup_form
from src.production_queries import plan
from src.fortescue import HEADER

B, R, F = "BHP", "Rio Tinto", "Fortescue"
DOCS = {c: {"company": c, "title": c + " report"} for c in (B, R, F)}
ALUMINA = "Give Rio Tinto’s 2025 alumina production in kilotonnes."
ORE = "Show WAIO’s Q4 FY25 iron ore output on a 100% basis in Mt for BHP."
MINE = "What was the Fortescue group total for ore mined in FY25?"
BAUXITE = "How many kt of bauxite did Rio Tinto produce in the December quarter of 2025?"
GUIDE = "What is BHP forecasting for FY26 copper output at Escondida?"


def follow(old, new, state=None):
    history = [dict(role="assistant", resolved_query=old, content="Previous answer", result={})] if old else []
    return resolve_conversation(new, history, DOCS, state or ConversationState())


def lookup(query, company, rows):
    return contextual_lookup(query, [company], [], DOCS, lambda metadata: (rows, []))


class Memory(unittest.TestCase):
    def test_quarter(self):
        q = follow(ALUMINA, "Now use the final quarter of the same reporting year, keeping the unit.")
        self.assertEqual(plan(q, R), ([("Alumina", "Group", None, "production", "Q4 2025")], "kt"))

    def test_scope(self):
        q = follow(ORE, "Keep that quarter and basis but change the operation to BMA and the commodity to steelmaking coal.")
        self.assertEqual(plan(q, B), ([("Steelmaking coal", "BMA", "100%", "production", "Q4 FY25")], "Mt"))

    def test_prior_year(self):
        q = follow(MINE, "What was the figure one financial year earlier?")
        row = dict(company=F, filename=F, period="FY25", metric="ore mined", unit="Mt",
                   product="Iron ore", operation="Group", basis="100%", page=2, amount="238.9",
                   evidence=HEADER + " | Total ore mined 238.9 216.9 10 60.0 5 1")
        self.assertIn("216.9 Mt", lookup(q, F, [row])["answer"])
        for bad in ([], [row, row], [dict(row, amount="237")], [dict(row, evidence="216.9")]):
            self.assertEqual(lookup(q, F, bad)["route"], "unsupported")

    def test_metric_switch(self):
        self.assertEqual(plan(lookup_form(BAUXITE, R), R)[0][0][3:], ("production", "Q4 2025"))
        q = follow(BAUXITE, "Switch to third-party shipments for the same commodity and period.")
        self.assertEqual(plan(q, R), ([("Bauxite", "Group", None, "third-party shipments", "Q4 2025")], "kt"))

    def test_endpoint(self):
        self.assertEqual(plan(lookup_form(GUIDE, B), B)[0][0][3:], ("guidance", "FY26"))
        row = dict(company=B, filename=B, period="FY26", metric="guidance", unit="kt",
                   product="Copper", operation="Escondida", basis="reported", page=1,
                   amount="1150", upper_bound="1250")
        q = follow(GUIDE, "What was its upper limit, in tonnes this time?")
        self.assertIn("1,250,000 t", lookup(q, B, [row])["answer"])
        self.assertEqual(lookup(q, B, [dict(row, operation="Group")])["route"], "unsupported")
        low = follow(GUIDE, "Give the lower bound in Mt")
        self.assertIn("1.15 Mt", lookup(low, B, [row])["answer"])

    def test_topic_reset(self):
        state = ConversationState(pending_question="Who produced the most copper?", pending_type="reporting_period")
        new = "Which two energy projects did Fortescue decide to discontinue?"
        self.assertEqual(follow(ORE, "Forget the production numbers. " + new, state), new)
        self.assertEqual(state.companies, [F])
        self.assertFalse(state.pending_question)

    def test_chain(self):
        q = follow(ALUMINA, "Use the last quarter")
        q = follow(q, "Convert that to Mt")
        q = follow(q, "Now use the full year")
        self.assertEqual(plan(q, R), ([("Alumina", "Group", None, "production", "2025")], "Mt"))

    def test_company(self):
        q = follow("Rio Tinto consolidated copper production in 2025 in kt", "What about BHP?")
        self.assertEqual(plan(q, B), ([("Copper", "Group", "reported", "production", "FY25")], "kt"))

    def test_no_guess(self):
        for prev in (None, "Compare Rio Tinto and BHP in 2025", "Rio Tinto 2025 and 2026 copper production",
                     "Rio Tinto copper and bauxite production in 2025", "What drove Rio Tinto output in 2025?"):
            q = "Use the final quarter"
            self.assertEqual(follow(prev, q), q)

    def test_incompatible(self):
        for q in ("Switch to third-party shipments for the same commodity and period.",
                  "Change the operation to BMA and the commodity to copper.",
                  "What was its lower limit in tonnes?", "How much is BHP spending on Jansen Stage 1?"):
            self.assertEqual(follow(ALUMINA, q), q)


if __name__ == "__main__":
    unittest.main(verbosity=2)
