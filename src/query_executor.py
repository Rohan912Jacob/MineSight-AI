from src.comparison_targets import valid_targets
from src.analytics_data import (
    load_facts,
    observations,
    fmt
)


METRIC_VIEWS = {
    "production": {
        "annual": "Annual production",
        "quarter": "Q4 production"
    },
    "shipments": {
        "annual": "Annual shipments",
        "quarter": "Q4 shipments"
    },
    "growth": {
        "annual": "Annual growth"
    },
    "ore_mined": {
        "annual": "Annual ore mined",
        "quarter": "Q4 ore mined"
    },
    "ore_processed": {
        "annual": "Annual ore processed",
        "quarter": "Q4 ore processed"
    }
}


def resolve_view(metric, period):
    """Convert a query metric into a dashboard view."""

    if not period:
        return None

    period = period.upper().strip()

    if period in {"FY25", "FY2025", "2025"}:
        frequency = "annual"

    elif period in {"Q4 FY25", "Q4 FY2025", "Q4 2025"}:
        frequency = "quarter"

    else:
        return None

    return METRIC_VIEWS.get(
        metric, {}
    ).get(frequency)


def resolve_unit(plan, metric):
    """Choose the requested or appropriate display unit."""

    if metric == "growth":
        return "%"

    if plan["unit"]:
        return plan["unit"]

    commodities = plan["commodities"]

    if any(
        commodity in commodities
        for commodity in [
            "Iron ore",
            "Energy coal",
            "Steelmaking coal",
            "Bauxite"
        ]
    ):
        return "Mt"

    if metric in {
        "shipments",
        "ore_mined",
        "ore_processed"
    }:
        return "Mt"

    return "kt"


def matches_basis(row, requested_basis):
    """Match ownership and reporting bases."""

    if not requested_basis:
        return True

    basis = row["basis"].lower()

    if requested_basis == "attributable":
        return basis in {
            "fortescue share",
            "rio share",
            "attributable"
        }

    return basis == requested_basis.lower()


def filter_records(records, plan):
    """Filter observations using validated query fields."""

    companies = plan["companies"]

    commodities = {
        c.casefold()
        for c in plan["commodities"]
    }

    operations = {
        op.casefold()
        for op in plan["operations"]
    }

    selected = []

    for row in records:

        if companies and row["company"] not in companies:
            continue

        if (
            commodities
            and row["product"].casefold() not in commodities
        ):
            continue

        if (
            operations
            and row["operation"].casefold() not in operations
        ):
            continue

        if not matches_basis(row, plan["basis"]):
            continue

        selected.append(row)

    return selected


def select_company_rows(records, plan):
    """Select one unambiguous reported figure per company."""

    if plan["operations"]:
        return records

    selected = []

    for company in plan["companies"]:

        company_rows = [
            row for row in records
            if row["company"] == company
        ]

        if not company_rows:
            continue

        group_rows = [
            row for row in company_rows
            if row["operation"] == "Group"
        ]

        if group_rows:
            company_rows = group_rows

        # Default Fortescue shipments to 100% basis
        if (
            company == "Fortescue"
            and not plan["basis"]
            and plan["metrics"] == ["shipments"]
        ):

            company_rows = [
                row for row in company_rows
                if row["basis"] == "100%"
            ]

        if len(company_rows) > 1:
            raise ValueError(
                f"Multiple reporting bases or operations "
                f"available for {company}. "
                "Please specify the required scope."
            )

        if company_rows:
            selected.append(company_rows[0])

    return selected


def validate_comparability(records):
    """Identify limitations in a comparison."""

    warnings = []

    periods = {
        row["ending"] for row in records
    }

    bases = {
        row["basis"] for row in records
    }

    operations = {
        row["operation"] for row in records
    }

    if len(periods) > 1:
        warnings.append(
            "The reporting periods end on different dates."
        )

    if len(bases) > 1:
        warnings.append(
            "Ownership and reporting bases differ."
        )

    if "Group" in operations and len(operations) > 1:
        warnings.append(
            "Company totals and individual operations "
            "represent different reporting scopes."
        )

    if any(
        row["company"] == "Fortescue"
        for row in records
    ):
        warnings.append(
            "Fortescue volumes are reported in wet metric tonnes."
        )

    return warnings


def execute_ranking(records, direction):
    """Rank available observations."""

    if direction not in {"highest", "lowest"}:
        raise ValueError(
            "Specify highest or lowest."
        )

    return sorted(
        records,
        key=lambda row: row["value"],
        reverse=direction == "highest"
    )


def execute_comparison(records):
    """Order reported observations by value."""

    return sorted(
        records,
        key=lambda row: row["value"],
        reverse=True
    )


def execute_lookup(records):
    """Return matching observations."""

    return records

def _target_rows(records, plan):
    """Require one unambiguous observation per requested target."""
    if not valid_targets(plan):
        raise ValueError("Please specify one product and scope per company.")
    selected = []
    for target in plan["targets"]:
        operation = target["operation"]
        part = dict(plan, companies=[target["company"]], commodities=[target["product"]],
                    operations=[operation] if operation else [])
        rows = select_company_rows(filter_records(records, part), part)
        if len(rows) != 1:
            raise ValueError(
                f"Expected one matching observation for {target['company']} "
                f"({target['product']}, {operation or 'company scope'}). "
                "Please check the reporting period and ownership basis."
            )
        selected.append(rows[0])
    return selected


def execute_plan(plan, facts):
    """Execute a supported structured query plan."""

    result = {
        "status": "success",
        "query": plan["query"],
        "route": plan["route"],
        "intent": plan["intent"],
        "records": [],
        "warnings": [],
        "missing_companies": [],
        "message": None,
        "unit": None
    }

    if plan["route"] not in {
        "sqlite",
        "structured_analytics"
    }:

        result["status"] = "skipped"
        result["message"] = plan.get("message")

        return result

    if plan["intent"] == "aggregation":

        result["status"] = "clarification"

        result["message"] = (
            "Aggregation requires verified, "
            "non-overlapping reporting scopes."
        )

        return result

    if len(plan["metrics"]) != 1:

        result["status"] = "clarification"
        result["message"] = "Please specify one metric."

        return result

    metric = plan["metrics"][0]

    view = resolve_view(metric, plan["period"])

    if not view:

        result["status"] = "unsupported"

        result["message"] = (
            "This metric or reporting period is not "
            "supported by the structured executor."
        )

        return result

    unit = resolve_unit(plan, metric)

    if unit not in {"kt", "Mt", "%"}:

        result["status"] = "unsupported"
        result["message"] = "Unsupported measurement unit."

        return result

    if not plan["companies"] and not plan["operations"]:

        result["status"] = "clarification"
        result["message"] = "Please specify a company."

        return result

    result["unit"] = unit

    records = observations(
        facts,
        view,
        unit
    )

    if plan.get("targets"):
        try:
            selected = _target_rows(records, plan)
            ordered = (execute_ranking(selected, plan["ranking_direction"])
                       if plan["intent"] == "ranking" else execute_comparison(selected))
            if any(row["metric"] != metric for row in ordered):
                raise ValueError("Please specify the shipment type for each scope.")
        except ValueError as error:
            result.update(status="clarification", message=str(error))
            return result
        result.update(records=ordered,
                      warnings=validate_comparability(selected))
        return result

    records = filter_records(records, plan)

    # Prevent comparisons across unrelated commodities
    products = {
        row["product"] for row in records
    }

    if len(products) > 1:

        result["status"] = "clarification"

        result["message"] = (
            "Multiple commodities were found. "
            "Please specify a single commodity."
        )

        return result

    try:

        records = select_company_rows(
            records,
            plan
        )

    except ValueError as error:

        result["status"] = "clarification"
        result["message"] = str(error)

        return result

    found_companies = {
        row["company"] for row in records
    }

    result["missing_companies"] = [
        company
        for company in plan["companies"]
        if company not in found_companies
    ]

    if not records:

        result["status"] = "no_data"

        result["message"] = (
            "No matching production records are available."
        )

        return result

    result["warnings"] = validate_comparability(records)

    if result["missing_companies"]:

        result["warnings"].append(
            "Unavailable data for "
            + ", ".join(result["missing_companies"])
            + ". Missing values are excluded."
        )

    if plan["intent"] == "ranking":

        if len(records) < 2:

            result["status"] = "insufficient_data"

            result["message"] = (
                "At least two observations are required "
                "for a ranking."
            )

            result["records"] = records

            return result

        if plan["ranking_direction"] not in {
            "highest", "lowest"
        }:

            result["status"] = "clarification"
            result["message"] = "Specify highest or lowest."

            return result

        records = execute_ranking(
            records,
            plan["ranking_direction"]
        )

    elif plan["intent"] == "comparison":

        records = execute_comparison(records)

    else:

        records = execute_lookup(records)

    result["records"] = records

    return result

if __name__ == "__main__":

    from src.index_manager import load_combined_index

    _, metadata = load_combined_index()

    facts, loading_warnings = load_facts(
        metadata=metadata
    )

    print("Total observations:", len(facts))

    for warning in loading_warnings:
        print("WARNING:", warning)

    def test_plan(
        query,
        companies,
        commodities,
        metric,
        intent="numerical_lookup",
        period="2025",
        basis=None,
        direction=None,
        operations=None
    ):

        return {
            "query": query,
            "route": (
                "sqlite"
                if intent == "numerical_lookup"
                else "structured_analytics"
            ),
            "intent": intent,
            "companies": companies,
            "commodities": commodities,
            "operations": operations or [],
            "metrics": [metric],
            "period": period,
            "basis": basis,
            "unit": None,
            "ranking_direction": direction
        }

    tests = [

        test_plan(
            "BHP copper production",
            ["BHP"],
            ["Copper"],
            "production",
            period="FY25"
        ),

        test_plan(
            "Highest copper production",
            ["BHP", "Rio Tinto", "Fortescue"],
            ["Copper"],
            "production",
            intent="ranking",
            direction="highest"
        ),

        test_plan(
            "Highest copper growth",
            ["BHP", "Rio Tinto", "Fortescue"],
            ["Copper"],
            "growth",
            intent="ranking",
            direction="highest"
        ),

        test_plan(
            "Compare iron ore shipments",
            ["Fortescue", "Rio Tinto"],
            ["Iron ore"],
            "shipments",
            intent="comparison"
        ),

        test_plan(
            "Fortescue attributable Q4 shipments",
            ["Fortescue"],
            ["Iron ore"],
            "shipments",
            period="Q4 FY25",
            basis="attributable"
        ),

        test_plan(
            "Rank BHP copper operations",
            ["BHP"],
            ["Copper"],
            "production",
            intent="ranking",
            direction="highest",
            period="FY25",
            operations=[
                "Escondida",
                "Antamina",
                "Pampa Norte",
                "Copper South Australia",
                "Carajás"
            ]
        ),

        test_plan(
            "Lowest BHP copper growth",
            ["BHP"],
            ["Copper"],
            "growth",
            intent="ranking",
            direction="lowest",
            period="FY25",
            operations=[
                "Escondida",
                "Antamina",
                "Pampa Norte",
                "Copper South Australia",
                "Carajás"
            ]
        ),

        test_plan(
            "Unavailable FY2030 production",
            ["BHP"],
            ["Copper"],
            "production",
            period="FY30"
        )
    ]

    for plan in tests:

        result = execute_plan(plan, facts)

        print("\n" + "=" * 70)
        print("Question:", plan["query"])
        print("Status:", result["status"])

        for row in result["records"]:

            print(
                row["company"],
                "|",
                row["operation"],
                "|",
                fmt(row["value"]),
                row["display_unit"],
                "|",
                row["basis"]
            )

        if result["message"]:
            print("Message:", result["message"])

        for warning in result["warnings"]:
            print("WARNING:", warning)