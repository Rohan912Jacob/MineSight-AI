"""Resolve short follow-ups using the last successful turn in this chat."""
import re

from src.query_decomposer import identify_entities, is_comparison_query
from src.query_router import (
    COMPANY_ALIASES, COMMODITY_ALIASES, identify_commodities,
    identify_query_type, normalise_query,
)


def _companies(text):
    return [name for name, aliases in COMPANY_ALIASES.items()
            if any(re.search(rf"\b{re.escape(a)}\b", text) for a in aliases)]


def _period(value):
    return re.sub(r"fy\s*(?:20)?(\d{2})", r"FY\1", value).replace("q", "Q")


def resolve_query(query, messages):
    """Return a standalone question. Unrecognised requests pass through unchanged."""
    if not messages or messages[-1].get("role") != "assistant":
        return query
    previous = messages[-1].get("resolved_query", "")
    if not previous:
        return query

    old = normalise_query(previous)
    text = normalise_query(query)
    companies = _companies(old)
    if len(companies) > 1:
        return query
    company = companies[0] if companies else ""

    if text in {"pages", "no pages", "how many pages", "and how many pages"}:
        if identify_query_type(previous) in {
            "company_availability", "document_inventory", "document_page_count"
        }:
            return f"How many pages does the {company + ' ' if company else ''}report contain?"
        return query

    # A full new question never inherits old slots.
    match = re.fullmatch(
        r"(what about|how about|and|include|add|also include) (.+?)(?: as well| too| please)?",
        text,
    )
    if not match:
        return query
    action, target = match.groups()
    adding = action in {"include", "also include", "add"}
    if not re.search(r"\b(production|produce|produced|output)\b", old):
        return query
    if re.search(r"\b(why|costs?|profit|growth|change|difference|revenue|sales|"
                 r"decline|increase|decrease|100|half|quarter|monthly)\b", old):
        return query

    commodities = identify_commodities(previous)
    periods = re.findall(r"\b(?:q[1-4] )?fy\s*(?:20)?\d{2}\b", old)
    if len(commodities) != 1 or len(periods) != 1:
        return query
    commodity = commodities[0]
    period = _period(periods[0])
    operations = identify_entities(previous)
    if any(x.startswith("Jansen") for x in operations):
        return query
    guidance = bool(re.search(r"\b(guidance|forecast|expected|projected)\b", old))

    new_ops = identify_entities(target)
    new_commodity = next((c for c, aliases in COMMODITY_ALIASES.items()
                          if target in aliases), None)
    new_company = next((c for c, aliases in COMPANY_ALIASES.items()
                        if target in aliases), None)

    if new_ops and len(new_ops) == 1 and normalise_query(new_ops[0]) == target:
        if adding:
            if not operations:
                return query
            operations = list(dict.fromkeys(operations + new_ops))
        else:
            operations = new_ops
    elif adding:
        return query
    elif new_commodity:
        commodity = new_commodity
        operations = []
    elif new_company:
        company = new_company
        operations = []
    elif re.fullmatch(r"(?:in |for )?(?:q[1-4] )?fy\s*(?:20)?\d{2}", target):
        period = _period(re.sub(r"^(in|for) ", "", target))
    else:
        return query

    owner = f"{company}'s " if company else ""
    metric = f"{owner}{commodity.lower()} production"
    if guidance:
        metric += " guidance"
    when = ("for " if guidance else "in ") + period
    if len(operations) > 1:
        if not adding and not is_comparison_query(previous):
            return query
        names = ", ".join(operations[:-1]) + " and " + operations[-1]
        return f"Compare {metric} at {names} {when}."
    where = f" at {operations[0]}" if operations else ""
    return f"What was {metric}{where} {when}?"


if __name__ == "__main__":
    import unittest

    class MemoryTests(unittest.TestCase):
        def follow(self, old, new):
            return resolve_query(new, [{"role": "assistant", "resolved_query": old}])

        def test_commodity(self):
            self.assertEqual(self.follow("What was BHP's copper production in FY25?",
                                         "What about iron ore?"),
                             "What was BHP's iron ore production in FY25?")

        def test_replace(self):
            self.assertEqual(self.follow("How much copper did Escondida produce in FY25?",
                                         "And Antamina?"),
                             "What was copper production at Antamina in FY25?")

        def test_add(self):
            q = self.follow("Compare copper production at Escondida and Antamina in FY25.",
                            "Include Pampa Norte as well.")
            self.assertEqual(q, "Compare copper production at Escondida, Antamina and Pampa Norte in FY25.")
            self.assertEqual(self.follow(q, "Add Antamina"), q)

        def test_guidance(self):
            q = self.follow("What is BHP's copper production guidance for FY26?", "And iron ore?")
            self.assertIn("iron ore production guidance for FY26", q)
            self.assertIn("guidance for FY27", self.follow(q, "What about FY27?"))

        def test_company(self):
            q = self.follow("What was BHP's copper production in FY25?", "What about Rio Tinto?")
            self.assertEqual(q, "What was Rio Tinto's copper production in FY25?")
            self.assertIn("Rio Tinto", self.follow(q, "And nickel?"))

        def test_reset(self):
            self.assertEqual(resolve_query("And Antamina?", []), "And Antamina?")

        def test_pages(self):
            self.assertEqual(self.follow("Do you have BHP?", "No, pages"),
                             "How many pages does the BHP report contain?")

        def test_unrelated(self):
            q = "How much is BHP spending on Jansen Stage 1?"
            self.assertEqual(self.follow("Compare copper production in FY25.", q), q)
            self.assertEqual(self.follow(q, "And Antamina?"), "And Antamina?")

        def test_ambiguous(self):
            self.assertEqual(self.follow("Compare copper and nickel production in FY25.",
                                         "And FY24?"), "And FY24?")

    unittest.main()
