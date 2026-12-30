"""Bind explicit product and scope phrases to their companies before filtering."""
import re

from src.query_router import COMPANY_ALIASES, COMMODITY_ALIASES, normalise_query


def _names(names):
    return "(?:" + "|".join(re.escape(n.casefold()) for n in names) + ")"


def _attached(text, company, names):
    owner = _names(COMPANY_ALIASES.get(company, [company]))
    label = _names(names)
    return bool(re.search(
        rf"\b(?:{owner} (?:s )?{label}|{label} (?:at|for|from|by) {owner})\b",
        text,
    ))


def bind_comparison(plan):
    """Recognise two explicitly named companies with a shared metric and period."""
    if plan["intent"] not in {"comparison", "ranking", "numerical_lookup"}:
        return
    companies = plan["companies"]
    products = plan["commodities"]
    if len(companies) != 2 or len(set(companies)) != 2 or not products:
        return
    text = normalise_query(plan["query"])
    mixed = len(products) > 1
    scoped = (products == ["Iron ore"] and plan["metrics"] == ["shipments"]
              and re.search(r"\bpilbara\b", text))
    if not (mixed or scoped):
        return

    def clarify(message):
        plan.update(route="clarification", message=message)

    if not plan["period"]:
        return clarify("Which reporting period should I use for the comparison?")
    if mixed and (len(products) != 2 or plan["metrics"] != ["growth"]):
        return clarify("Please compare one commodity at a time, or specify two annual growth rates.")
    if mixed and (plan["operations"] or re.search(r"\b(?:mine|site|pilbara|group|operation)\b", text)):
        return clarify("Please specify one company and product per growth comparison target.")
    if scoped and any(op.casefold() not in {"group", "pilbara"} for op in plan["operations"]):
        return clarify("Which shipment scope should I use for each company?")
    if re.search(r"\b(?:excluding|except|without|instead of|rather than)\b", text):
        return clarify("Please specify the included scope for each company.")

    targets = []
    for company in companies:
        if mixed:
            matches = [p for p in products if _attached(
                text, company, COMMODITY_ALIASES.get(p, [p]))]
            if len(matches) != 1:
                return clarify("Which commodity should I use for each company?")
            product, operation = matches[0], None
        else:
            matches = [op for op in ("Group", "Pilbara") if _attached(text, company, [op])]
            if len(matches) != 1:
                return clarify("Please name each company's shipment scope, such as Group or Pilbara.")
            product, operation = products[0], matches[0]
        targets.append(dict(company=company, product=product, operation=operation))

    if {t["product"] for t in targets} != set(products):
        return clarify("Which commodity belongs to each company?")
    if scoped and {t["operation"] for t in targets} != {"Pilbara", "Group"}:
        return clarify("Which company is the Pilbara figure for?")
    plan.update(targets=targets, route="structured_analytics")
    if plan["intent"] != "ranking":
        plan["intent"] = "comparison"


def valid_targets(plan):
    targets = plan.get("targets") or []
    return (
        len(targets) == 2
        and len({t["company"] for t in targets}) == 2
        and {t["company"] for t in targets} == set(plan["companies"])
        and {t["product"] for t in targets} == set(plan["commodities"])
        and plan["intent"] in {"comparison", "ranking"}
        and (
            (plan["metrics"] == ["growth"] and len(plan["commodities"]) == 2
             and not plan["operations"] and all(t["operation"] is None for t in targets))
            or (plan["metrics"] == ["shipments"] and plan["commodities"] == ["Iron ore"]
                and {t["operation"] for t in targets} == {"Group", "Pilbara"})
        )
    )
