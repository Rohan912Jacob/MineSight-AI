"""Check model-proposed entity roles against the user's text and catalogue."""
import re

from src.data_catalogue import norm

KEY = ("company", "operation", "product", "period", "metric")


def mentioned(text, label):
    return bool(re.search(r"(?<!\w)" + re.escape(norm(label)) + r"(?!\w)", text))


def ground(question, payload, catalogue):
    text = norm(question)
    flags = payload.get("unresolved")
    if not isinstance(flags, list):
        raise ValueError("Missing constraints")
    companies = {norm(c) for c in catalogue.values("company")}
    sites = {norm(s) for s in catalogue.values("operation")}
    named = [c for c in companies if mentioned(text, c)]
    products = {norm(p) for p in catalogue.values("product")}
    explicit = [p for p in products if mentioned(text, p)]
    for t in payload["targets"]:
        if any(v is not None and not isinstance(v, str) for v in t.values()):
            raise ValueError("Invalid target label")
        company, site, product = (norm(t.get(k) or "") for k in ("company", "operation", "product"))
        # Only correct a role reversal or duplicated site with one explicit owner.
        if (len(named) == 1 and company in sites - companies and mentioned(text, company)
                and (site == company or (site == named[0] and site not in sites))
                and catalogue.select(company=named[0], operation=company)):
            t["company"], t["operation"] = named[0], company
        # A clipped model label must have a unique completion spelled out in the question.
        if (len(product) >= 3 and product not in products and len(explicit) == 1
                and not mentioned(text, product) and explicit[0].startswith(product)
                and sum(p.startswith(product) for p in products) == 1):
            t["product"] = explicit[0]
    for i, t in enumerate(payload["targets"], 1):
        if not all(t.get(k) for k in KEY):
            continue
        scope = {k:t[k] for k in KEY}
        choices = catalogue.values("basis", **scope)
        if len(choices) < 2:
            continue
        named_bases = {norm(b) for b in choices if mentioned(text, b)}
        chosen = norm(t.get("basis") or "")
        covered = {norm(other.get("basis") or "") for other in payload["targets"]
                   if all(norm(other.get(k) or "") == norm(t[k]) for k in KEY)}
        if chosen not in named_bases or not named_bases <= covered:
            flags.append(f"Specify reporting basis for target {i}. Available options include "
                         + " or ".join(choices) + ".")
