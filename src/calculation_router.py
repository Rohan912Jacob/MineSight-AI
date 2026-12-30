import re

from src.query_router import (
    normalise_query,
    identify_commodities
)

from src.query_decomposer import identify_entities

from src.intent_validator import (
    extract_companies,
    extract_periods,
    extract_basis
)

from src.analytics_data import observations, fmt

from src.analytical_calculations import (
    calculate_difference,
    calculate_contribution, combined_numerator,
    discover_operations,
    rank_operations
)


def overlapping_bases(query):
    """Detect a request to sum overlapping ownership views, not to show both."""
    text = normalise_query(query)
    if (re.search(r"\b(?:excluding|without|instead|rather|except|not)\b", text)
            or not re.search(r"\b(?:reported|attributable|equity share)\b", text)
            or not re.search(r"\b100\s*(?:%|per\s*cent\b)|\bfull (?:basis|ownership)\b", query, re.I)):
        return False
    return bool(re.search(r"\b(?:sum|combine|combined|adding|aggregate)\b", text)
                or (re.search(r"\badd\b", text) and
                    re.search(r"\b(?:together|total|sum|plus)\b", text)))


def guidance_comparison(query):
    """Translate annual copper guidance questions for the existing PDF reader."""
    text = normalise_query(query)
    companies = extract_companies(query)
    periods = extract_periods(query)
    if companies == ["Rio Tinto"] and periods == ["2025"]:
        company, period = "Rio Tinto", "2025"
    elif companies == ["BHP"] and periods in (["FY25"], ["FY2025"]):
        company, period = "BHP", "FY25"
    else:
        return None
    if not {"copper", "guidance"} <= set(text.split()):
        return None
    if not re.search(r"\b(?:above|below|exceed|beat|miss|versus|vs|compare|against)\b", text):
        return None
    allowed = set((
        "how much far by many what did was is the top of upper end lower bottom "
        "above below exceed beat miss compare versus vs actual output production "
        "against in its finish range to for kt mt copper guidance 2025 fy25 fy2025 "
        "rio tinto riotinto bhp group annual please show and gap difference between"
    ).split())
    if set(text.split()) - allowed or "%" in query or re.search(r"\bkt\b.*\bmt\b|\bmt\b.*\bkt\b", text):
        return None
    return f"{company} copper production vs guidance {period} " + ("Mt" if "mt" in text.split() else "kt")


def identify_calculation(query):

    text = normalise_query(query)

    contribution_terms = (
        r"\b(percentage of|proportion of|"
        r"contribution to|contribute to|"
        r"what share of|how much of)\b"
    )

    difference_terms = (
        r"\b(difference|how much more|"
        r"how much less|gap between|"
        r"exceed by|percentage points?|by how many (?:kt|mt|kilotonnes)|"
        r"how far apart|how many (?:kt|mt|kilotonnes) (?:more|less)|exceeded)\b"
    )

    ranking_terms = (
        r"\b(rank|ranking|highest|lowest|"
        r"largest|smallest|greatest|"
        r"most|least|fastest|slowest)\b"
    )

    if re.search(contribution_terms, text):
        return "contribution"

    if re.search(difference_terms, text):
        return "difference"

    if re.search(ranking_terms, text):
        return "ranking"

    return None


def identify_metric(query):

    text = normalise_query(query)

    growth_terms = (
        r"\b(growth|increase|decrease|"
        r"decline|improvement|change|"
        r"grew|fell|yoy|percentage points?)\b"
    )

    if re.search(growth_terms, text):
        return "growth"

    return "production"


def identify_direction(query):

    text = normalise_query(query)

    lowest_terms = (
        r"\b(lowest|smallest|least|"
        r"slowest|largest decline|"
        r"greatest decline|biggest decline|"
        r"largest decrease)\b"
    )

    if re.search(lowest_terms, text):
        return "lowest"

    return "highest"

def handle_calculation(query, facts):

    calculation = identify_calculation(query)

    if not calculation:
        return None

    text = normalise_query(query)

    # Leave unsupported questions to existing routes
    if re.search(
        r"\b(guidance|forecast|shipments?|"
        r"expenditure|revenue|profit|"
        r"costs?|prices?|why|processed|mined|quarter|quarterly|q[1-4]|monthly|daily)\b",
        text
    ):
        return None

    companies = extract_companies(query)
    commodities = identify_commodities(query)
    operations = identify_entities(query)
    periods = extract_periods(query)
    basis = extract_basis(query)

    # First release supports BHP FY25 operation analytics
    if companies != ["BHP"]:
        return None

    if len(commodities) != 1:
        return None

    if len(periods) != 1:
        return None

    if periods[0] not in {"FY25", "FY2025"}:
        return None

    if basis not in {None, "reported"}:
        return None

    commodity = commodities[0]

    metric = identify_metric(query)

    direction = identify_direction(query)

    view = (
        "Annual growth"
        if metric == "growth"
        else "Annual production"
    )

    unit = (
        "Mt"
        if commodity in {
            "Iron ore",
            "Steelmaking coal",
            "Energy coal"
        }
        else "kt"
    )

    if re.search(r"\bkt\b", text):
        unit = "kt"

    elif re.search(r"\bmt\b", text):
        unit = "Mt"

    records = discover_operations(
        facts,
        company="BHP",
        commodity=commodity,
        view=view,
        unit=unit,
        basis="reported"
    )

    if not records:
        return None

    # Match operations explicitly requested by the user
    if operations:

        requested = {
            name.casefold()
            for name in operations
        }

        records = [
            row for row in records
            if row["operation"].casefold() in requested
        ]

        if len(records) != len(requested):
            return None

    if not records:
        return None

    result = {
        "calculation": calculation,
        "commodity": commodity,
        "metric": metric,
        "period": "FY25",
        "records": records,
        "answer": None
    }

    # --------------------------------------------------
    # Percentage contribution
    # --------------------------------------------------

    if calculation == "contribution":

        if not operations or len(records) != len(operations):
            return None
        combined = re.search(r"\b(together|combined|collectively|in total)\b", text)
        if combined or len(records) > 1:
            # Require explicit, distinct sites and reject unparsed qualifiers.
            if not combined or len(records) < 2 or commodity != "Copper":
                return None
            remainder = text
            for site in operations:
                remainder, count = re.subn(
                    rf"\b{re.escape(normalise_query(site))}\b", " ", remainder
                )
                if count != 1:
                    return None
            allowed = set(("what percentage of bhp group fy25 fy2025 copper came from "
                           "together combined collectively in total and did contribute "
                           "to production output reported the share proportion how much "
                           "was by operations at account for accounted produced").split())
            if set(remainder.split()) - allowed or any(r["page"] != 1 for r in records):
                return None
        if re.search(r"\b(each|separately|individually)\b", text):
            return None

        if metric != "production":
            return None

        totals = [
            row
            for row in observations(
                facts,
                "Annual production",
                unit
            )
            if row["company"] == "BHP"
            and row["product"] == commodity
            and row["operation"] == "Group"
            and row["basis"] == "reported"
        ]

        if len(totals) != 1:
            return None

        numerator = combined_numerator(records, totals[0])
        contribution = calculate_contribution(numerator, totals[0])
        result["records"] = [numerator, totals[0]]
        parts = " + ".join(fmt(row["value"]) for row in records)
        amount = f"({parts})" if len(records) > 1 else parts

        result["answer"] = (
            f"**{contribution['operation']}** accounted for "
            f"**{contribution['contribution']}%** of BHP's "
            f"reported {commodity.lower()} production "
            f"in FY25.\n\n"
            f"**Calculation**\n\n"
            f"{amount} {unit} ÷ "
            f"{fmt(contribution['company_total'])} {unit} "
            f"× 100 = "
            f"**{contribution['contribution']}%**"
        )

    # --------------------------------------------------
    # Absolute difference
    # --------------------------------------------------

    elif calculation == "difference":

        if len(records) != 2 or len(operations) != 2:
            return None

        ordered = sorted(
            records,
            key=lambda row: row["value"],
            reverse=True
        )

        first, second = ordered

        difference = calculate_difference(
            first,
            second
        )

        display_unit = difference["unit"]

        value = fmt(
            difference["absolute_difference"]
        )

        if metric == "growth":

            result["answer"] = (
                f"The difference in FY25 "
                f"{commodity.lower()} production growth "
                f"between **{first['operation']}** and "
                f"**{second['operation']}** was "
                f"**{value} percentage points**."
            )

        else:

            result["answer"] = (
                f"The absolute difference in FY25 "
                f"{commodity.lower()} production between "
                f"**{first['operation']}** and "
                f"**{second['operation']}** was "
                f"**{value} {display_unit}**.\n\n"
                f"**Calculation**\n\n"
                f"{fmt(first['value'])} {display_unit} − "
                f"{fmt(second['value'])} {display_unit} "
                f"= **{value} {display_unit}**"
            )

    # --------------------------------------------------
    # Operation rankings
    # --------------------------------------------------

    elif calculation == "ranking":

        if len(records) < 2:
            return None

        if not operations and not re.search(
            r"\b(mines?|operations?|sites?|assets?)\b",
            text
        ):
            return None

        ranked = rank_operations(
            records,
            direction=direction
        )

        result["records"] = ranked

        best = ranked[0]

        winners = [
            row["operation"]
            for row in ranked
            if row["rank"] == 1
        ]

        winner_names = ", ".join(winners)

        if metric == "growth":

            heading = "Production growth"
            value = f"{best['value']:+g}%"

        else:

            heading = "Production"
            value = f"{fmt(best['value'])} {unit}"

        lines = [
            f"### FY25 {commodity} — {heading} ranking",
            "",
            f"**{winner_names}** recorded the "
            f"{direction} reported value of **{value}**.",
            "",
            f"| Rank | Operation | {heading} |",
            "|---:|---|---:|"
        ]

        for row in ranked:

            if metric == "growth":
                display = f"{row['value']:+g}%"

            else:
                display = f"{fmt(row['value'])} {unit}"

            lines.append(
                f"| {row['rank']} | "
                f"{row['operation']} | "
                f"{display} |"
            )

        result["answer"] = "\n".join(lines)

    if result["answer"]:

        sources = sorted({
            f"{row['filename']}, page {row['page']}"
            for row in result["records"]
        })

        result["answer"] += (
            "\n\n**Source** — "
            + ", ".join(sources)
        )

        result["answer"] += (
            "\n\n*Calculated using BHP's reported figures. "
            "Ownership bases may differ between operations.*"
        )

    return result

if __name__ == "__main__":

    from src.analytics_data import load_facts
    from src.index_manager import load_combined_index

    _, metadata = load_combined_index()

    facts, warnings = load_facts(
        metadata=metadata
    )

    questions = [

        (
            "What percentage of BHP's copper production "
            "came from Escondida in FY25?",
            "64.70%"
        ),

        (
            "What percentage of BHP's copper production "
            "came from Antamina in FY25?",
            "5.90%"
        ),

        (
            "What was the difference in BHP copper "
            "production between Escondida and "
            "Antamina in FY25?",
            "1,186"
        ),

        (
            "Rank BHP's copper operations by "
            "production in FY25.",
            "Escondida"
        ),

        (
            "Which BHP copper operation experienced "
            "the largest decline in FY25?",
            "Antamina"
        ),

        (
            "Which BHP copper mine had the "
            "highest growth in FY25?",
            "Escondida"
        ),

        (
            "What was the difference in copper "
            "production growth between BHP's "
            "Escondida and Antamina in FY25?",
            "33 percentage points"
        )
    ]

    passed = 0

    for question, expected in questions:

        print("\n" + "=" * 70)
        print("Question:", question)

        result = handle_calculation(
            question,
            facts
        )

        if result is None:

            print("FAIL: Not routed")
            continue

        print("\n", result["answer"])

        if expected in result["answer"]:

            print("\nPASS")
            passed += 1

        else:

            print("\nFAIL: Expected", expected)

    print("\n" + "=" * 70)

    print(
        f"Value presence checks: "
        f"{passed}/{len(questions)}"
    )

    print("\n--- Fallback checks ---")

    fallback_questions = [
        "How much is BHP spending on Jansen Stage 1?",
        "What was Rio Tinto's copper production?",
        "Rank BHP copper operations in FY2030.",
        "What is BHP's copper guidance for FY26?"
    ]

    for question in fallback_questions:

        result = handle_calculation(
            question,
            facts
        )

        print(
            "PASS" if result is None else "FAIL",
            question
        )