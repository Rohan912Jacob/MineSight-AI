import re
from copy import deepcopy

from src.query_router import (
    COMPANY_ALIASES,
    identify_commodities,
    normalise_query
)

from src.query_decomposer import identify_entities
from src.location_lookup import repair


def extract_companies(query):
    """Extract explicitly mentioned known companies."""

    text = normalise_query(repair(query))

    companies = []

    for company, aliases in COMPANY_ALIASES.items():

        for alias in aliases:

            pattern = rf"\b{re.escape(alias)}\b"

            if re.search(pattern, text):

                companies.append(company)
                break

    return companies


_QUARTERS = {
    "first": 1, "1st": 1, "second": 2, "2nd": 2,
    "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "final": 4,
}
_QUARTER = re.compile(
    r"\b(?:q\s*([1-4])|(" + "|".join(_QUARTERS) + r")[ -]+quarter)\b", re.I
)
_YEAR = r"\b(?:FY\s*(?:20)?\d{2}|20\d{2})\b"


def extract_periods(query):
    """Keep explicit quarter and year together, including year-first forms."""
    def quarter(match):
        return "Q" + (match[1] or str(_QUARTERS[match[2].lower()]))

    text = _QUARTER.sub(quarter, query)
    text = re.sub(r"\blast quarter of (?=" + _YEAR + ")", "Q4 ", text, flags=re.I)
    pattern = (
        rf"\b(Q[1-4])\b[ -]+(?:(?:of|in)\s+)?({_YEAR})"
        rf"|({_YEAR})[ -]+(Q[1-4])\b|({_YEAR})"
    )
    periods = []
    for q1, y1, y2, q2, year in re.findall(pattern, text, re.I):
        value = re.sub(r"\s+", "", y1 or y2 or year)
        periods.append(f"{q1 or q2} {value}".strip().upper())
    return list(dict.fromkeys(periods))


def _ambiguous_quarter(query, periods):
    # Never turn an unresolved quarter request into an annual lookup.
    markers = re.findall(r"\b(?:q\s*[1-4]|quarters?(?![ -]+ends?\b)|quarterly)\b", query, re.I)
    if not markers:
        return False
    return len(markers) > 1 or not any(p.startswith("Q") for p in periods)


def extract_basis(query):
    """Identify ownership basis while respecting exclusions."""

    text = query.casefold()

    text = text.replace("’", "'")

    text = re.sub(r"\s+", " ", text).strip()

    full_basis = (
        r"\b100\s*(?:%|percent\b|per cent\b)"
    )

    # Detect explicitly excluded 100% production.

    excluded_full_basis = re.search(
        r"\b(?:excluding|exclude|without|"
        r"instead of|rather than|not|except)\s+"
        r"(?:(?:using|on|the|a|an|its)\s+)*"
        + full_basis,
        text
    )

    # Remove excluded references before interpreting
    # the requested ownership basis.

    if excluded_full_basis:

        text = text[
            :excluded_full_basis.start()
        ] + text[
            excluded_full_basis.end():
        ]

    # Explicitly reject excluded attributable references.

    excluded_attributable = re.search(
        r"\b(?:excluding|exclude|without|"
        r"instead of|rather than|not)\s+"
        r"(?:(?:using|on|the|a|an|its)\s+)*"
        r"(?:attributable|equity share|"
        r"ownership share|own share)\b",
        text
    )

    if excluded_attributable:

        text = (
            text[:excluded_attributable.start()]
            + text[excluded_attributable.end():]
        )

    # Explicit 100% basis.

    if re.search(full_basis, text):
        return "100%"

    # Attributable ownership.

    if re.search(
        r"\b(?:own share|attributable|"
        r"equity share|ownership share|"
        r"attributable share|equity basis)\b"
        r"|'s share\b",
        text
    ):
        return "attributable"

    # Consolidated reporting.

    if re.search(
        r"\bconsolidated\b",
        text
    ):
        return "consolidated"

    # Explicit reported basis.

    if re.search(
        r"\b(?:as reported|reported basis|"
        r"reported production|reported output|"
        r"reported volumes?)\b",
        text
    ):
        return "reported"

    if excluded_full_basis and re.search(
        r"\breported\b",
        text
    ):
        return "reported"

    # Do not assume an alternative ownership basis
    # when the user has only specified an exclusion.

    return None


def extract_unit(query):
    """Identify explicitly requested measurement units."""

    text = query.lower()

    if re.search(r"\b(kt|kilotonnes?)\b", text):
        return "kt"

    if re.search(r"\b(mt|million tonnes?)\b", text):
        return "Mt"

    if re.search(r"\b(tonnes?|metric tons?)\b", text):
        return "t"

    return None


def validate_intent(query, parsed_intent):
    """Validate and correct the LLM's interpretation."""

    result = deepcopy(parsed_intent)

    corrections = []

    text = normalise_query(repair(query))

    def update(field, value):

        old_value = result.get(field)

        if old_value != value:

            corrections.append({
                "field": field,
                "original": old_value,
                "corrected": value
            })

            result[field] = value

    # 1. Company validation

    companies = extract_companies(query)

    if companies:
        update("companies", companies)
        update("scope", "specific")


    # 2. Commodity validation

    commodities = list(identify_commodities(query))
    # Supplement incomplete alias coverage with explicit report products.
    # Never merge unverified model suggestions into an explicit selection.
    for product in ("Alumina", "Bauxite", "Primary aluminium", "Recycled aluminium"):
        if product not in commodities and re.search(
            rf"\b{re.escape(product.casefold())}\b", text
        ):
            commodities.append(product)

    if commodities:
        update("commodities", commodities)

    # 3. Operation validation

    operations = identify_entities(query)

    if operations:

        update("operations", operations)

        operation_names = {
            name.lower() for name in operations
        }

        filtered_companies = [
            company
            for company in result.get("companies", [])
            if company.lower() not in operation_names
        ]

        update("companies", filtered_companies)


    # 4. Reporting period

    periods = extract_periods(query)

    unclear_quarter = _ambiguous_quarter(query, periods)
    if unclear_quarter or len(periods) > 1:
        update("period", None)
    elif len(periods) == 1:
        update("period", periods[0])

    elif len(periods) == 0:
        update("period", None)

    # 5. Ownership basis and units

    update("basis", extract_basis(query))
    update("unit", extract_unit(query))

  
    # 6. Location questions

    if re.search(
        r"\b(location|locations|located|where|"
        r"geographical|geographic)\b",
        text
    ) and re.search(
        r"\b(mines?|operations?|sites?)\b",
        text
    ):

        update("intent", "location_lookup")
        update("metrics", ["location"])

        if companies:
            update("requires_clarification", False)


    # 7. Growth and expenditure

    growth_terms = re.search(
        r"\b(growth|improvement|improved|increase|"
        r"increased|decrease|decreased|decline|"
        r"declined|grew|yoy|percentage changes?|percent changes?|"
        r"per cent changes?)\b",
        text
    )

    production_terms = re.search(
    r"\b(production|produce|produced|"
    r"producer|producers|output)\b",
    text
)

    if growth_terms and production_terms:

        if text.startswith("why"):

            update("intent", "explanation")
            update("metrics", ["production", "growth"])

            if companies or operations:
                update("requires_clarification", False)

        elif not re.search(
            r"\b(cost|revenue|profit|guidance)\b",
            text
        ):
            update("metrics", ["growth"])

    if re.search(
        r"\b(spending|expenditure|capex|investment)\b",
        text
    ):
        if not production_terms:
            update("metrics", ["expenditure"])

    # 8. Ranking detection

    highest = re.search(
        r"\b(highest|greatest|largest|most|"
        r"biggest|fastest)\b",
        text
    )

    lowest = re.search(
        r"\b(lowest|smallest|least|slowest)\b",
        text
    )

    if (highest or lowest) and not (
        highest and lowest
    ) and not text.startswith("why"):

        update("intent", "ranking")

        update(
            "ranking_direction",
            "highest" if highest else "lowest"
        )

        if not companies and re.search(
            r"\b(company|companies|miner|miners)\b",
            text
        ):
            update("scope", "all")

        if production_terms and not growth_terms:
            update("metrics", ["production"])

                
        if not periods:

            update("requires_clarification", True)

        elif (
            len(periods) == 1
            and len(commodities) == 1
            and result.get("metrics") in (
                ["production"],
                ["growth"]
            )
            and result.get("scope") in {
                "all",
                "specific"
            }
            and result.get("ranking_direction") in {
                "highest",
                "lowest"
            }
            and not re.search(
                r"\b(combined|aggregate|profit|"
                r"profitable|cost|revenue|"
                r"guidance|forecast)\b",
                text
            )
        ):

            update("requires_clarification", False)


    # 9. Combined production safeguards


    if re.search(
        r"\b(combined|aggregate|aggregated)\b",
        text
    ) and "ore" in text.split():

        if not commodities:
            update("requires_clarification", True)

    # --------------------------------------------------
    # 10. Follow-up detection
    # --------------------------------------------------

    if re.match(
        r"^(what about|how about|and|include|add)\b",
        text
    ) and not production_terms:

        update("intent", "follow_up")
        update("requires_clarification", True)

    # --------------------------------------------------
    # 11. Document inventory
    # --------------------------------------------------

    if result.get("intent") == "document_lookup":

        if not companies and re.search(
            r"\b(which|what|list|all)\b",
            text
        ) and re.search(
            r"\b(company reports|documents|reports)\b",
            text
        ):

            if not result.get("companies"):
                update("scope", "all")

    # --------------------------------------------------
    # 12. Multiple reporting periods
    # --------------------------------------------------

    if unclear_quarter or len(periods) > 1:
        update("requires_clarification", True)

    return {
        "query": query,
        "original_intent": parsed_intent,
        "validated_intent": result,
        "corrections": corrections,
        "correction_count": len(corrections)
    }

if __name__ == "__main__":

    import json

    from src.intent_parser import parse_intent

    questions = [
        "What was BHP's copper production in FY25?",

        "Which mining company experienced the greatest "
        "improvement in copper output?",

        "Compare iron ore shipments between "
        "Fortescue and Rio Tinto in 2025.",

        "Could you give me the locations of "
        "all of fortescues mines?",

        "Which company produced the most "
        "combined ore by weight?",

        "Why did Rio Tinto's copper production increase?",

        "What about Antamina?",

        "What was FMG's share of Q4 FY25 shipments?",

        "How much is BHP spending on Jansen Stage 1?",

        "Which company reports do you have?"
    ]

    total_corrections = 0

    for question in questions:

        print("\n" + "=" * 70)
        print("Question:", question)

        parsed = parse_intent(question)

        validated = validate_intent(
            question,
            parsed["parsed_intent"]
        )

        print("\nValidated intent:")

        print(json.dumps(
            validated["validated_intent"],
            indent=4,
            ensure_ascii=False
        ))

        print(
            "\nCorrections:",
            validated["correction_count"]
        )

        for correction in validated["corrections"]:

            print(
                f"  {correction['field']}: "
                f"{correction['original']} -> "
                f"{correction['corrected']}"
            )

        total_corrections += validated["correction_count"]

    print("\n" + "=" * 70)
    print("Total questions:", len(questions))
    print("Total corrections:", total_corrections)