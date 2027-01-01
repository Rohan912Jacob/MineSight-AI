"""Opt-in execution of catalogue lookups and side-by-side comparisons."""
from decimal import Decimal, localcontext

from src.catalogue_intent import FIELDS, inspect_intent, interpret
from src.data_catalogue import DIMENSIONS

MASS = {"t": 0, "kt": 3, "Mt": 6}


def convert(value, source, target):
    if source == target:
        return value
    if source not in MASS or target not in MASS:
        raise ValueError(f"Cannot convert {source} to {target}.")
    with localcontext() as context:
        context.prec = max(context.prec, len(value.as_tuple().digits))
        return value.scaleb(MASS[source] - MASS[target])


def plan_request(request, catalogue):
    """Resolve all targets before returning any answer. Never infer a ranking."""
    checked = inspect_intent(request, catalogue)
    action = checked["action"]
    plan = dict(action=action, status="ready", steps=[], issues=[], warnings=list(catalogue.warnings))
    if action not in {"lookup", "comparison"}:
        plan.update(status="defer", issues=[f"Use the existing {action} route."])
        return plan
    if checked["unresolved"] or not checked["targets"]:
        plan.update(status="clarification", issues=checked["unresolved"] or ["Specify a target."])
        return plan
    steps = []
    for index, item in enumerate(checked["targets"], 1):
        t = item["target"]
        prefix = f"Target {index}"
        if item["omitted_fields"]:
            plan["issues"].append(f"{prefix} needs " + ", ".join(item["omitted_fields"]))
            continue
        if item["status"] != "unique":
            fields = item["unknown_fields"] or item["differing_fields"]
            detail = " (" + ", ".join(fields) + ")" if fields else ""
            plan["issues"].append(f"{prefix} is {item['status']}" + detail)
            continue
        match = catalogue.resolve(**{k: t[k] for k in FIELDS if t[k] is not None})
        row = match.observation
        if t["operation"] is None and row.operation.casefold() != "group":
            plan["issues"].append(f"{prefix} needs an explicit operation. Only {row.operation} matched.")
            continue
        unit = t["requested_unit"] or row.unit
        if unit != row.unit and (unit not in MASS or row.unit not in MASS):
            plan["issues"].append(f"{prefix} cannot convert {row.unit} to {unit}.")
            continue
        if any(previous == row for previous, _ in steps):
            plan["issues"].append(f"{prefix} repeats an earlier observation.")
            continue
        steps.append((row, unit))
    if plan["issues"]:
        plan["status"] = {"review": "clarification", "matched": "clarification"}.get(
            checked["status"], checked["status"])
        return plan
    if len(steps) > 1:
        differences = [k for k in ("metric", "period", "product", "basis", "operation")
                       if len({getattr(row, k) for row, _ in steps}) > 1]
        if len({unit for _, unit in steps}) > 1:
            differences.append("display unit")
        if differences:
            plan["warnings"].append("Rows differ in " + ", ".join(differences) + ".")
        plan["warnings"].append("Shown side by side. No ranking or common reporting dates assumed.")
    plan["steps"] = steps
    return plan


def execute_request(request, catalogue):
    """Produce JSON-safe records with source units and pages. No generated numbers."""
    plan = plan_request(request, catalogue)
    steps = plan.pop("steps")
    records = []
    for row, unit in steps:
        record = {k: getattr(row, k) for k in DIMENSIONS}
        record.update(
            amount=str(row.amount),
            upper_bound=None if row.upper_bound is None else str(row.upper_bound),
            display_unit=unit,
            value=format(convert(row.amount, row.unit, unit), "f"),
            high=None if row.upper_bound is None else format(convert(row.upper_bound, row.unit, unit), "f"),
            sources=[dict(page=s.page, origin=s.origin) for s in row.sources],
        )
        records.append(record)
    if plan["status"] == "ready":
        plan["status"] = "success"
    return dict(plan, records=records)


def run_question(question, catalogue, *, generate):
    """Optional Phase 10.3 bridge. The caller supplies a generator explicitly."""
    parsed = interpret(question, catalogue, generate=generate)
    request = dict(action=parsed["action"], targets=[t["target"] for t in parsed["targets"]],
                   unresolved=parsed["unresolved"])
    return dict(execute_request(request, catalogue), usage=parsed["usage"])
