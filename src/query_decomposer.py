import re


MINING_ENTITIES = [
    "Escondida",
    "Antamina",
    "Pampa Norte",
    "Copper South Australia",
    "Carajás",
    "WAIO",
    "Samarco",
    "Jansen Stage 1",
    "Jansen Stage 2",
    "BMA",
    "NSWEC"
]


COMPARISON_KEYWORDS = [
    "compare",
    "comparison",
    "versus",
    "vs",
    "difference",
    "higher",
    "lower",
    "between",
    "more than",
    "less than"
]


def identify_entities(query):
    """Identify known mining entities in a question."""

    entities = []

    for entity in MINING_ENTITIES:

        pattern = rf"\b{re.escape(entity)}\b"

        if re.search(pattern, query, re.IGNORECASE):
            entities.append(entity)

    return entities


def is_comparison_query(query):
    """Determine whether a question requests a comparison."""

    for keyword in COMPARISON_KEYWORDS:

        pattern = rf"\b{re.escape(keyword)}\b"

        if re.search(pattern, query, re.IGNORECASE):
            return True

    return False

COMMODITIES = [
    "steelmaking coal",
    "energy coal",
    "iron ore",
    "copper",
    "nickel",
    "potash",
    "zinc",
    "gold"
]


def extract_period(query):
    """Extract financial reporting periods."""

    pattern = r"\b(?:Q[1-4]\s+)?FY\s?\d{2,4}\b"

    match = re.search(pattern, query, re.IGNORECASE)

    if match:
        return match.group().upper()

    return None


def extract_commodity(query):
    """Extract the commodity mentioned in the question."""

    for commodity in COMMODITIES:

        pattern = rf"\b{re.escape(commodity)}\b"

        if re.search(pattern, query, re.IGNORECASE):
            return commodity

    return None

def decompose_query(query):
    """Break supported comparison questions into subqueries."""

    entities = identify_entities(query)

    comparison = is_comparison_query(query)

    commodity = extract_commodity(query)

    period = extract_period(query)

    # Preserve ordinary questions
    if not comparison or len(entities) < 2:
        return [query]

    # Initially support production comparisons only
    production_terms = [
        "production",
        "produce",
        "produced",
        "output"
    ]

    if not any(
        re.search(rf"\b{term}\b", query, re.IGNORECASE)
        for term in production_terms
    ):
        return [query]

    # Avoid incorrectly converting forecasts into actual production
    if re.search(
        r"\b(guidance|forecast|expected|projected)\b",
        query,
        re.IGNORECASE
    ):
        return [query]

    if not commodity or not period:
        return [query]

    subqueries = []

    for entity in entities:

        subquery = (
            f"What was the {commodity} production "
            f"at {entity} in {period}?"
        )

        subqueries.append(subquery)

    return subqueries

if __name__ == "__main__":

    test_queries = [

        "Compare copper production at Escondida "
        "and Antamina in FY25.",

        "How much copper did Antamina produce in FY25?",

        "Compare iron ore production at WAIO "
        "and Samarco in FY25.",

        "What is the difference between copper production "
        "at Escondida and Pampa Norte in FY25?",

        "How much is BHP spending on Jansen Stage 1?",

        "Compare production guidance at Escondida "
        "and Antamina for FY26.",

        "Compare copper production at Escondida, "
        "Antamina and Pampa Norte in FY25."
    ]

    for query in test_queries:

        print("\n" + "=" * 70)

        print(f"Original question: {query}")

        print(f"Entities: {identify_entities(query)}")

        print(f"Commodity: {extract_commodity(query)}")

        print(f"Period: {extract_period(query)}")

        print(f"Comparison: {is_comparison_query(query)}")

        subqueries = decompose_query(query)

        print(f"Number of queries: {len(subqueries)}")

        for index, subquery in enumerate(subqueries, start=1):

            print(f"Query {index}: {subquery}")