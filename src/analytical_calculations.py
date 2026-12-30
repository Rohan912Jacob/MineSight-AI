from decimal import Decimal, ROUND_HALF_UP

from src.analytics_data import observations


def calculate_difference(first, second):
    """Calculate a signed difference between two observations."""

    required_fields = [
        "product",
        "metric",
        "display_unit",
        "period",
        "ending",
        "basis"
    ]

    for field in required_fields:

        if first[field] != second[field]:

            raise ValueError(
                f"Incompatible {field}: "
                f"{first[field]} vs {second[field]}"
            )

    if first["metric"] == "guidance":
        raise ValueError(
            "Guidance ranges require separate calculations."
        )

    if (
        (first["operation"] == "Group")
        != (second["operation"] == "Group")
    ):
        raise ValueError(
            "Cannot directly compare a company total "
            "with an individual operation."
        )

    difference = first["value"] - second["value"]

    unit = first["display_unit"]

    if unit == "%":
        unit = "percentage points"

    return {
        "first": first["label"],
        "second": second["label"],
        "signed_difference": difference,
        "absolute_difference": abs(difference),
        "unit": unit
    }


def calculate_contribution(operation, total):
    """Calculate an operation's share of a reported total."""

    required_fields = [
        "company",
        "filename",
        "product",
        "period",
        "ending",
        "display_unit",
        "basis"
    ]

    for field in required_fields:

        if operation[field] != total[field]:

            raise ValueError(
                f"Incompatible contribution field: {field}"
            )

    if operation["metric"] != "production":
        raise ValueError(
            "Contribution requires production data."
        )

    if total["metric"] != "production":
        raise ValueError(
            "Denominator must be a production total."
        )

    if total["operation"] != "Group":
        raise ValueError(
            "Denominator must be a company total."
        )

    if operation["operation"] == "Group":
        raise ValueError(
            "Numerator must be an individual operation."
        )

    if total["value"] <= 0:
        raise ValueError(
            "Company production must be positive."
        )

    if (
        operation["value"] < 0
        or operation["value"] > total["value"]
    ):
        raise ValueError(
            "Operation production is outside the total."
        )

    percentage = (
        operation["value"]
        / total["value"]
        * Decimal("100")
    )

    percentage = percentage.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

    return {
        "company": operation["company"],
        "operation": operation["operation"],
        "commodity": operation["product"],
        "production": operation["value"],
        "company_total": total["value"],
        "unit": operation["display_unit"],
        "contribution": percentage,
        "period": operation["period"]
    }


def combined_numerator(rows, total):
    """Add distinct reported operations after checking each against the same total."""
    if not rows or len({r["operation"].casefold() for r in rows}) != len(rows):
        raise ValueError("Expected distinct operations.")
    for row in rows:
        calculate_contribution(row, total)
    if len(rows) == 1:
        return rows[0]
    return dict(rows[0], operation=" + ".join(r["operation"] for r in rows),
                value=sum(r["value"] for r in rows),
                label=" + ".join(r["operation"] for r in rows))


def discover_operations(
    facts,
    company,
    commodity,
    view="Annual production",
    unit="kt",
    basis=None
):
    """Discover available operations without hardcoding names."""

    records = observations(facts, view, unit)

    selected = []

    for row in records:

        if row["company"] != company:
            continue

        if row["product"].casefold() != commodity.casefold():
            continue

        if row["operation"] == "Group":
            continue

        if basis and row["basis"] != basis:
            continue

        selected.append(row)

    operation_names = [
        row["operation"] for row in selected
    ]

    if len(operation_names) != len(set(operation_names)):

        raise ValueError(
            "Multiple reporting bases detected. "
            "Specify the required ownership basis."
        )

    return selected


def rank_operations(
    records,
    direction="highest"
):
    """Rank operation records and preserve ties."""

    if not records:
        return []

    if direction not in {"highest", "lowest"}:
        raise ValueError("Invalid ranking direction.")

    for field in [
        "company",
        "product",
        "metric",
        "period",
        "display_unit",
        "basis"
    ]:

        if len({row[field] for row in records}) > 1:

            raise ValueError(
                f"Cannot rank incompatible {field} values."
            )

    ordered = sorted(
        records,
        key=lambda row: row["value"],
        reverse=direction == "highest"
    )

    ranked = []

    previous_value = None
    rank = 0

    for position, row in enumerate(ordered, start=1):

        if row["value"] != previous_value:
            rank = position

        ranked.append({
            **row,
            "rank": rank
        })

        previous_value = row["value"]

    return ranked

if __name__ == "__main__":

    from src.analytics_data import load_facts, fmt

    from src.index_manager import load_combined_index

    _, metadata = load_combined_index()

    facts, warnings = load_facts(
        metadata=metadata
    )

    for warning in warnings:
        print("WARNING:", warning)

    print("\n--- Automatic operation discovery ---")

    copper = discover_operations(
        facts,
        company="BHP",
        commodity="Copper",
        basis="reported"
    )

    for row in copper:

        print(
            row["operation"],
            "|",
            fmt(row["value"]),
            row["display_unit"]
        )

    assert len(copper) == 5

    print("\n--- Production ranking ---")

    ranked = rank_operations(copper)

    for row in ranked:

        print(
            row["rank"],
            row["operation"],
            fmt(row["value"]),
            row["display_unit"]
        )

    assert ranked[0]["operation"] == "Escondida"

    print("\n--- Production difference ---")

    escondida = next(
        row for row in copper
        if row["operation"] == "Escondida"
    )

    antamina = next(
        row for row in copper
        if row["operation"] == "Antamina"
    )

    difference = calculate_difference(
        escondida,
        antamina
    )

    print(
        "Escondida vs Antamina:",
        fmt(difference["absolute_difference"]),
        difference["unit"]
    )

    assert (
        difference["absolute_difference"]
        == Decimal("1186.0")
    )

    print("\n--- Percentage contributions ---")

    production = observations(
        facts,
        "Annual production",
        "kt"
    )

    totals = [
        row for row in production
        if row["company"] == "BHP"
        and row["product"] == "Copper"
        and row["operation"] == "Group"
        and row["basis"] == "reported"
    ]

    assert len(totals) == 1

    total = totals[0]

    contribution_sum = Decimal("0")

    for row in ranked:

        result = calculate_contribution(
            row,
            total
        )

        print(
            result["operation"],
            "|",
            f"{result['contribution']}%"
        )

        contribution_sum += result["contribution"]

    print(
        "Total contribution:",
        f"{contribution_sum}%"
    )

    assert abs(
        contribution_sum - Decimal("100")
    ) <= Decimal("0.05")

    print("\n--- Growth ranking ---")

    growth = discover_operations(
        facts,
        company="BHP",
        commodity="Copper",
        view="Annual growth",
        basis="reported"
    )

    growth_ranked = rank_operations(
        growth,
        direction="lowest"
    )

    for row in growth_ranked:

        print(
            row["rank"],
            row["operation"],
            f"{row['value']:+g}%"
        )

    assert growth_ranked[0]["operation"] == "Antamina"

    print("\n--- Percentage point difference ---")

    growth_difference = calculate_difference(
        growth_ranked[-1],
        growth_ranked[0]
    )

    print(
        growth_difference["absolute_difference"],
        growth_difference["unit"]
    )

    assert (
        growth_difference["absolute_difference"]
        == Decimal("33")
    )

    print("\n--- Invalid comparison safeguard ---")

    try:

        calculate_difference(
            escondida,
            growth_ranked[0]
        )

    except ValueError as error:

        print("PASS:", error)

    else:

        raise AssertionError(
            "Incompatible metrics were accepted."
        )

    print("\nAll analytical checks passed.")