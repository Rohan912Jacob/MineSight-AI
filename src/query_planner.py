from copy import deepcopy
from src.comparison_targets import bind_comparison
import re

STRUCTURED_METRICS = {
    "production",
    "shipments",
    "ore_mined",
    "ore_processed",
    "growth",
    "guidance"
}


RETRIEVAL_METRICS = {
    "expenditure",
    "revenue",
    "profit",
    "cost",
    "location"
}


def create_query_plan(validated_result, available_companies):

    intent = deepcopy(
        validated_result["validated_intent"]
    )

    query = validated_result["query"]

    companies = intent["companies"]
    metrics = set(intent["metrics"])

    available_companies = list(available_companies)

    plan = {
        "query": query,
        "intent": intent["intent"],
        "route": None,
        "companies": companies,
        "commodities": intent["commodities"],
        "operations": intent["operations"],
        "metrics": intent["metrics"],
        "period": intent["period"],
        "unit": intent["unit"],
        "basis": intent["basis"],
        "ranking_direction": intent["ranking_direction"],
        "requires_llm": False,
        "message": None
    }

    # --------------------------------------------------
    # 1. Conversation follow-ups
    # --------------------------------------------------

    if intent["intent"] == "follow_up":

        plan["route"] = "conversation_memory"

        return plan

    # --------------------------------------------------
    # 2. Check company availability
    # --------------------------------------------------

    missing_companies = [
        company
        for company in companies
        if company not in available_companies
    ]

    if missing_companies:

        plan["route"] = "unsupported"

        plan["message"] = (
            "No indexed reports for "
            + ", ".join(missing_companies)
            + ". Available companies include "
            + ", ".join(available_companies)
            + "."
        )

        return plan

    # --------------------------------------------------
    # 3. Expand all-company requests
    # --------------------------------------------------

    if intent["scope"] == "all" and not companies:

        plan["companies"] = available_companies

    # --------------------------------------------------
    # 4. Document metadata
    # --------------------------------------------------

    if intent["intent"] == "document_lookup":

        plan["route"] = "metadata"

        return plan

    # Financial research questions

    if re.search(
        r"\b(profit|profits|profitability|"
        r"profitable|revenue|ebitda|"
        r"operating margin|net income)\b",
        query.lower()
    ):

        plan["route"] = "rag"
        plan["requires_llm"] = True

        return plan

        # Unsupported production reporting periods

    period = intent.get("period")

    supported_periods = {
        "FY25",
        "FY2025",
        "2025",
        "Q4 FY25",
        "Q4 FY2025",
        "Q4 2025"
    }

    if (
        period
        and period.upper() not in supported_periods
        and intent["intent"] in {
            "numerical_lookup",
            "comparison",
            "ranking"
        }
        and metrics
        and metrics.issubset({
            "production",
            "growth",
            "shipments",
            "ore_mined",
            "ore_processed"
        })
        and not re.search(
            r"\b(guidance|forecast|expected|"
            r"projected|target|estimate)\b",
            query.lower()
        )
        and len(re.findall(
            r"\b(?:fy\s*(?:20)?\d{2}|20\d{2})\b",
            query.lower()
        )) == 1
    ):

        plan["route"] = "unsupported"

        plan["message"] = (
            f"Actual production data for {period} "
            "is unavailable in the current structured "
            "database. The available production "
            "observations cover the 2025 reporting year."
        )

        return plan

    # --------------------------------------------------
    # 5. Clarification
    # --------------------------------------------------

    if intent["requires_clarification"]:

        plan["route"] = "clarification"

        if (
            intent["intent"] == "ranking"
            and not intent["commodities"]
        ):

            plan["message"] = (
                "Which commodity and reporting period "
                "would you like to compare?"
            )

        elif (
            intent["intent"] == "ranking"
            and not intent["period"]
        ):

            plan["message"] = (
                "Which reporting period should I use "
                "for the ranking?"
            )

        elif (
            intent["intent"] == "location_lookup"
            and not plan["companies"]
        ):

            plan["message"] = (
                "Which company should I search? "
                "You can also select all companies."
            )

        else:

            plan["message"] = (
                "Could you clarify the metric, company "
                "or reporting period?"
            )

        return plan

    # --------------------------------------------------
    # 6. Location enquiries
    # --------------------------------------------------

    if intent["intent"] == "location_lookup":

        plan["route"] = "location_retrieval"
        plan["requires_llm"] = True

        return plan

    # --------------------------------------------------
    # 7. Explanatory questions
    # --------------------------------------------------

    if intent["intent"] == "explanation":

        plan["route"] = "rag"
        plan["requires_llm"] = True

        return plan

    # --------------------------------------------------
    # 8. Financial and narrative information
    # --------------------------------------------------

    if metrics.intersection(RETRIEVAL_METRICS):

        plan["route"] = "rag"
        plan["requires_llm"] = True

        return plan

    # --------------------------------------------------
    # 9. Structured numerical queries
    # --------------------------------------------------

    if metrics and metrics.issubset(STRUCTURED_METRICS):

        if intent["intent"] in {
            "ranking",
            "comparison",
            "aggregation"
        }:

            plan["route"] = "structured_analytics"

        elif intent["intent"] in {
            "numerical_lookup",
            "guidance"
        }:

            plan["route"] = "sqlite"

        else:

            plan["route"] = "rag"
            plan["requires_llm"] = True

        if plan["route"] in {"sqlite", "structured_analytics"}:
            bind_comparison(plan)
        return plan

    # --------------------------------------------------
    # 10. Fallback
    # --------------------------------------------------

    plan["route"] = "rag"
    plan["requires_llm"] = True

    return plan

if __name__ == "__main__":

    import json

    from src.intent_parser import parse_intent
    from src.intent_validator import validate_intent

    available_companies = [
        "BHP",
        "Rio Tinto",
        "Fortescue"
    ]

    questions = [
        "What was BHP's copper production in FY25?",

        "Which mining company experienced the "
        "greatest improvement in copper output?",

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

        "Which company reports do you have?",

        "What was Woodside's LNG production in FY25?",

        "Which company had the highest copper "
        "production in 2025?"
    ]

    route_counts = {}

    for question in questions:

        print("\n" + "=" * 70)

        parsed = parse_intent(question)

        validated = validate_intent(
            question,
            parsed["parsed_intent"]
        )

        plan = create_query_plan(
            validated,
            available_companies
        )

        print("Question:", question)
        print("Route:", plan["route"])
        print("Companies:", plan["companies"])
        print("Metrics:", plan["metrics"])
        print("Period:", plan["period"])
        print("Basis:", plan["basis"])
        print("Requires answer LLM:", plan["requires_llm"])

        if plan["message"]:
            print("Message:", plan["message"])

        route = plan["route"]

        route_counts[route] = route_counts.get(
            route, 0
        ) + 1

    print("\n" + "=" * 70)
    print("ROUTE SUMMARY")

    print(json.dumps(route_counts, indent=4))