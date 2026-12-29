"""Early checks for unsupported MineSight requests. No model or database imports."""
import re

# Recognised names are separate from report availability. Extend with vetted aliases.
ALIASES = {
    "BHP": ("BHP Group",),
    "Fortescue": ("FMG", "Fortescue Metals Group"),
    "Rio Tinto": ("RioTinto",),
    "Woodside": ("Woodside Energy",),
    "Newmont": ("Newmont Corporation",),
    "Vale": ("Vale SA", "Vale S.A."),
    "Glencore": ("Glencore plc",),
    "Anglo American": (),
    "South32": (),
    "Freeport-McMoRan": ("Freeport McMoRan",),
}

YEAR = re.compile(r"\b(?:fy\s*((?:20)?\d{2})|(20\d{2}))\b", re.I)
VOLUME = re.compile(
    r"\b(?:production|output|produce[ds]?|shipments?|ship(?:ped)?|"
    r"ore (?:mined|processing|processed)|process(?:ed|ing)?|mined)\b", re.I
)
OTHER = re.compile(
    r"\b(?:guidance|ranges?|forecasts?|expected|projected|projections?|targets?|"
    r"estimat\w*|outlook|plans?|planned|capacity|scenario|assume|hypothetical|"
    r"why|explain|when|where|first production|start of production|"
    r"profit\w*|revenue|costs?|spending|capex|prices?|reports?|documents?)\b", re.I
)


def canonical(name):
    key = name.casefold().strip()
    for company, aliases in ALIASES.items():
        if any(key == n.casefold() for n in (company, *aliases)):
            return company
    return name.strip()


def coverage_message(query, docs):
    """Return an explanation for a definite coverage issue, else let routing continue."""
    text = " ".join(query.casefold().replace("’", "'").split())
    indexed = {}
    for doc in docs.values():
        indexed.setdefault(canonical(doc["company"]), []).append(doc)

    named = set()
    for company in set(ALIASES) | set(indexed):
        for alias in (company, *ALIASES.get(company, ())):
            if re.search(r"(?<!\w)" + re.escape(alias.casefold()) + r"(?!\w)", text):
                named.add(company)
                break

    missing = sorted(named - indexed.keys())
    if missing:
        return (
            "No indexed report for " + ", ".join(missing) + ". "
            + ("Available companies include " + ", ".join(sorted(indexed)) + "."
               if indexed else "No company reports are indexed.")
        )

    # The restriction on evidence matters: ordinary financial questions still use RAG.
    if (re.search(r"\bprofit(?:s|able|ability)?\b", text)
            and re.search(r"\b(?:solely|only|alone|just)\b", text)
            and re.search(r"\b(?:tonnes?|tons?|tonnage|volumes?|weight|output|production)\b", text)
            and not re.search(r"\b(?:costs?|prices?|revenue|margins?)\b", text)):
        return (
            "Production tonnage alone cannot establish profitability. "
            "A comparison requires revenue and costs for each product "
            "over the same period."
        )

    matches = list(YEAR.finditer(text))
    if (not named or len(matches) != 1 or OTHER.search(text)
            or not VOLUME.search(text)):
        return None
    # Only decline clearly requested actuals beyond the indexed reporting years.
    if not re.search(r"\b(?:actuals?|actually|was|were|did|produced|shipped|processed|mined)\b", text):
        return None

    years = []
    for company in named:
        for doc in indexed[company]:
            year = YEAR.fullmatch(str(doc.get("financial_year", "")).strip())
            if year is None:
                return None
            years.append(int(year[1] or year[2]) % 100 + 2000)
    requested = matches[0]
    if not years or (int(requested[1] or requested[2]) % 100 + 2000) <= max(years):
        return None
    return (
        f"Actual operating volumes for {requested[0].upper()} are unavailable "
        f"in the indexed reports for {', '.join(sorted(named))}. "
        f"The latest indexed reporting year for this selection is {max(years)}."
    )


if __name__ == "__main__":
    import unittest

    class CoverageTests(unittest.TestCase):
        docs = {c: dict(company=c, financial_year=2025)
                for c in ("BHP", "Rio Tinto", "Fortescue")}

        def test_missing(self):
            for company in ("Newmont", "Glencore", "Vale", "Woodside"):
                with self.subTest(company=company):
                    self.assertIn("No indexed report for " + company,
                                  coverage_message(f"What was {company}'s output?", self.docs))

        def test_new_report(self):
            docs = dict(self.docs, new=dict(company="Vale", financial_year=2026))
            self.assertIsNone(coverage_message("What was Vale's output in 2026?", docs))

        def test_actuals(self):
            for q in ("What was Rio Tinto's actual full-year copper production for 2030?",
                      "Give Fortescue's actual iron ore shipments in FY32.",
                      "How much copper did BHP actually produce in FY35?",
                      "Give Rio Tinto's actual 2032 annual bauxite output.",
                      "What were FMG's actual FY40 ore processing volumes?"):
                with self.subTest(q=q):
                    self.assertIn("unavailable", coverage_message(q, self.docs))

        def test_profit(self):
            self.assertIn("cannot establish profitability", coverage_message(
                "Which ore is most profitable for BHP based solely on tonnes produced?", self.docs))

        def test_fallthrough(self):
            for q in ("How much copper did BHP produce in FY25?",
                      "What was Rio Tinto's 2026 copper guidance?",
                      "What range did BHP give for FY26 Samarco production in Mt?",
                      "Compare FY25 actual production to FY26 guidance for BHP.",
                      "What was BHP's profit in FY25?",
                      "How much is BHP spending on Jansen Stage 1?",
                      "When was first production expected at Jansen in FY31?",
                      "What was FMG's share of Q4 FY25 shipments?",
                      "What was BHP's output in FY24?",
                      "Rank BHP copper operations in FY25."):
                with self.subTest(q=q):
                    self.assertIsNone(coverage_message(q, self.docs))

    unittest.main()
