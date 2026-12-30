"""
MineSight AI — Intelligent Query Router

Connects LLM-based intent parsing, deterministic
validation, query planning and structured execution.
"""

from time import perf_counter
import re
from src.intent_parser import parse_intent
from src.intent_validator import validate_intent
from src.query_planner import create_query_plan
from src.query_executor import execute_plan
from src.comparison_targets import valid_targets

from src.analytics_data import load_facts, fmt


def get_available_companies(docs):
    """Read available companies from indexed reports."""

    return sorted({
        doc["company"]
        for doc in docs.values()
    })


def interpret_question(query, docs):
    """Interpret a question and create an execution plan."""

    start = perf_counter()

    available = get_available_companies(docs)

    parsed = parse_intent(query)

    validated = validate_intent(
        query,
        parsed["parsed_intent"]
    )

    plan = create_query_plan(
        validated,
        available
    )

    return {
        "query": query,
        "raw_intent": parsed["parsed_intent"],
        "validated_intent": validated["validated_intent"],
        "corrections": validated["corrections"],
        "plan": plan,
        "planning_time": perf_counter() - start,
        "input_tokens": parsed["input_tokens"],
        "output_tokens": parsed["output_tokens"]
    }

def format_structured_answer(result, plan, docs):

    records = result["records"]

    if not records:

        return (
            result.get("message")
            or "No matching records were found."
        )

    intent = plan["intent"]

    mixed = len({r["product"] for r in records}) > 1
    commodity = "Annual production" if mixed else records[0]["product"]

    metric = records[0]["metric"].replace(
        "_", " "
    ).title()

    unit = records[0]["display_unit"]

    def display_value(row):

        if row["display_unit"] == "%":

            return f"{row['value']:+g}%"

        return (
            f"{fmt(row['value'])} "
            f"{row['display_unit']}"
        )

    lines = []

    # --------------------------------------------------
    # Heading
    # --------------------------------------------------

    lines.append(
        f"### {commodity} — {metric}"
    )

    lines.append("")

    # --------------------------------------------------
    # Ranking summary
    # --------------------------------------------------

    if plan.get("targets") and len(records) == 2:
        if mixed:
            for row in records:
                movement = "rose" if row["value"] > 0 else "fell" if row["value"] < 0 else "was unchanged"
                lines.append(f"**{row['company']}** · {row['product']} production {movement} "
                             f"({display_value(row)}).")
                lines.append("")
        elif records[0]["value"] == records[1]["value"]:
            lines.extend(["Both scopes reported equal shipments.", ""])
        else:
            winner = records[0]
            direction = "less" if winner["value"] < records[1]["value"] else "more"
            lines.extend([f"**{winner['company']}** ({winner['operation']}) shipped {direction} "
                          f"at **{display_value(winner)}**.", ""])

    elif intent == "ranking":

        top_value = records[0]["value"]

        winners = [
            row for row in records
            if row["value"] == top_value
        ]

        names = []

        for row in winners:

            if row["operation"] == "Group":
                names.append(row["company"])

            else:
                names.append(
                    f"{row['operation']} "
                    f"({row['company']})"
                )

        direction = plan["ranking_direction"]

        lines.append(
            f"**{', '.join(names)}** recorded the "
            f"{direction} reported value of "
            f"**{display_value(records[0])}** "
            f"among the available observations."
        )

        lines.append("")

    # --------------------------------------------------
    # Single numerical answer
    # --------------------------------------------------

    elif len(records) == 1:

        row = records[0]

        location = (
            ""
            if row["operation"] == "Group"
            else f" at **{row['operation']}**"
        )

        lines.append(
            f"**{row['company']}** reported "
            f"**{display_value(row)}**"
            f"{location} in {row['period']}."
        )

        lines.append("")

    # --------------------------------------------------
    # Evidence table
    # --------------------------------------------------

    label = "Product / operation" if mixed else "Operation"
    lines.extend([
        f"| Company | {label} | Period | "
        "Period end | Basis | Value | Source |",

        "|---|---|---|---|---|---:|---|"
    ])

    for row in records:
        scope = f"{row['product']} / {row['operation']}" if mixed else row["operation"]
        lines.append(
            f"| {row['company']} "
            f"| {scope} "
            f"| {row['period']} "
            f"| {row['ending']} "
            f"| {row['basis']} "
            f"| {display_value(row)} "
            f"| {row['source']} |"
        )

    # --------------------------------------------------
    # Missing company data
    # --------------------------------------------------

    for company in result.get("missing_companies", []):

        lines.append(
            f"| {company} | — | — | — | — "
            f"| Unavailable | — |"
        )

    # --------------------------------------------------
    # Reporting limitations
    # --------------------------------------------------

    warnings = result.get("warnings", [])

    if warnings:

        lines.append("")
        lines.append("**Reporting notes**")
        lines.append("")

        for warning in dict.fromkeys(warnings):

            lines.append(f"- {warning}")

    # --------------------------------------------------
    # Document references
    # --------------------------------------------------

    lines.append("")
    lines.append("**Sources**")
    lines.append("")

    sources = sorted({
        (
            row["company"],
            row["filename"],
            row["page"]
        )
        for row in records
    })

    for company, filename, page in sources:

        document = docs.get(filename, {})

        title = (
            document.get("title")
            or document.get("original_filename")
            or filename
        )

        lines.append(
            f"- **{company}** — {title}, page {page}"
        )

    return "\n".join(lines)



def validate_execution_plan(plan):
    """Check whether structured execution is appropriate."""

    query = plan["query"].lower()

    metrics = plan["metrics"]

    period = plan["period"]

    # Unsupported analytical requests
    if re.search(
        r"\b(profitability|reserves?|resources?|"
        r"recovery|grade|emissions?|"
        r"productivity|efficiency|"
        r"margins?|market share)\b",
        query
    ):
        return False

    # Derived calculations use the existing
    # dedicated calculation router.
    if re.search(
        r"\b(percentage of|what share of|"
        r"difference|how much more|"
        r"how much less|contribution)\b",
        query
    ):
        return False

    # Multiple metrics need separate handling
    if len(metrics) != 1:
        return False

    if metrics[0] not in {
        "production",
        "growth",
        "shipments",
        "ore_mined",
        "ore_processed"
    }:
        return False

    # Never silently select an unknown period
    if not period:
        return False

    if period.upper() not in {
        "FY25",
        "FY2025",
        "2025",
        "Q4 FY25",
        "Q4 FY2025",
        "Q4 2025"
    }:
        return False

    # Avoid mixing explicit financial and calendar years
    if (
        period.upper().startswith(("FY", "Q4 FY"))
        and "Rio Tinto" in plan["companies"]
    ):
        return False

    if (
        "calendar" in query
        and any(
            company in {"BHP", "Fortescue"}
            for company in plan["companies"]
        )
    ):
        return False

    # No automatic aggregation yet
    if plan["intent"] == "aggregation":
        return False

    # Require explicit commodity for rankings
    if (
        plan["intent"] == "ranking"
        and not plan["commodities"]
    ):
        return False

    if plan.get("targets"):
        return valid_targets(plan)

    if len(plan["commodities"]) > 1:
        return False

    # Company-level production rankings must
    # have a well-defined reporting scope.
    if (
        plan["intent"] == "ranking"
        and not plan["operations"]
        and re.search(
            r"\b(mines?|operations?|sites?|assets?)\b",
            query
        )
    ):
        return False

    return True

def intelligent_route(query, metadata, docs):
    """Plan and execute supported analytical questions."""

    start = perf_counter()

    interpretation = interpret_question(
        query,
        docs
    )

    plan = interpretation["plan"]

    route = plan["route"]

    response = {
        "query": query,
        "route": route,
        "plan": plan,
        "corrections": interpretation["corrections"],
        "planning_time": interpretation["planning_time"],
        "input_tokens": interpretation["input_tokens"],
        "output_tokens": interpretation["output_tokens"],
        "handled": False,
        "answer": None,
        "records": [],
        "total_time": None
    }

    # --------------------------------------------------
    # Clarification and unavailable companies
    # --------------------------------------------------

    if route in {
        "clarification",
        "unsupported"
    }:

        response["handled"] = True

        response["answer"] = plan["message"]

        response["total_time"] = perf_counter() - start

        return response

    # --------------------------------------------------
    # Structured numerical execution
    # --------------------------------------------------

    if route in {
        "sqlite",
        "structured_analytics"
    }:

        if not validate_execution_plan(plan):

            response["route"] = "fallback"

            response["total_time"] = (
                perf_counter() - start
            )

            return response

        facts, warnings = load_facts(
            metadata=metadata
        )

        result = execute_plan(
            plan,
            facts
        )

        result["warnings"].extend(warnings)

        response["execution_status"] = result["status"]

        if result["status"] == "success":

            # Prevent an incomplete operation comparison
            # from being presented as complete.
            if plan["operations"] and not plan.get("targets"):

                requested = {
                    op.casefold()
                    for op in plan["operations"]
                }

                found = {
                    row["operation"].casefold()
                    for row in result["records"]
                }

                if requested != found:

                    response["route"] = "fallback"

                    response["total_time"] = (
                        perf_counter() - start
                    )

                    return response

            # Do not rank company totals against
            # individual mines.
            if (
                plan["intent"] == "ranking"
                and not plan["operations"]
                and not plan.get("targets")
                and any(
                    row["operation"] != "Group"
                    for row in result["records"]
                )
            ):

                response["route"] = "fallback"

                response["total_time"] = (
                    perf_counter() - start
                )

                return response

            response["handled"] = True

            response["records"] = result["records"]

            response["answer"] = format_structured_answer(
                result,
                plan,
                docs
            )

            if not response["answer"]:
                raise ValueError(
                "Structured answer formatter returned an empty response."
                )

        elif result["status"] in {
            "clarification",
            "insufficient_data"
        }:

            response["handled"] = True

            response["answer"] = result["message"]

        else:

            response["route"] = "fallback"

    # Other routes remain with the existing pipeline

    response["total_time"] = perf_counter() - start

    return response

if __name__ == "__main__":
    from src.ollama_manager import ensure_ollama_running
    from src.llm import MODEL_NAME

    ensure_ollama_running(MODEL_NAME)
    from src.index_manager import load_combined_index
    from src.company_search import catalogue

    _, metadata = load_combined_index()

    docs = catalogue(metadata)

    questions = [

        "Who was the biggest copper producer "
        "among the companies in 2025?",

        "Which company achieved the greatest "
        "increase in copper production in 2025?",

        "Which company recorded the lowest "
        "copper output in 2025?",

        "Show me the iron ore shipments of "
        "Rio Tinto and Fortescue for 2025.",

        "How much iron ore did FMG process "
        "during FY25?",

        "Which company recorded the highest "
        "copper production?",

        "What drove the increase in Rio Tinto's "
        "copper production?",

        "What was Woodside's LNG output in 2025?",

        "Which company was the most profitable "
        "in 2025?",

        "What was BHP's copper production in FY30?"
    ]

    handled = 0

    for question in questions:

        print("\n" + "=" * 70)

        print("Question:", question)

        try:

            result = intelligent_route(
                question,
                metadata,
                docs
            )

            print("Route:", result["route"])

            print("Handled:", result["handled"])

            print(
                "Planning time:",
                round(result["planning_time"], 3),
                "seconds"
            )

            print(
                "Companies:",
                result["plan"]["companies"]
            )

            print(
                "Metrics:",
                result["plan"]["metrics"]
            )

            print(
                "Period:",
                result["plan"]["period"]
            )

            if result["handled"]:

                handled += 1

                print("\nAnswer:\n")

                print(result["answer"])

            else:

                print(
                    "\nDeferred to existing pipeline."
                )

        except Exception as error:

            print("ERROR:", error)

    print("\n" + "=" * 70)

    print(
        f"Handled by intelligent router: "
        f"{handled}/{len(questions)}"
    )