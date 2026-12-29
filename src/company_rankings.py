"""Bounded annual group production rankings. Other requests use the existing router."""
import re
import sqlite3

PRODUCTS = {
    "copper": "Copper", "iron ore": "Iron ore", "bauxite": "Bauxite",
    "alumina": "Alumina", "primary aluminium": "Primary aluminium",
    "nickel": "Nickel", "energy coal": "Energy coal",
    "steelmaking coal": "Steelmaking coal",
}
# Deliberately exclude operations, named companies, ownership modifiers,
# units, growth, guidance, other metrics, quarterly and mixed-period requests.
VOCAB = set("""who which what company companies miner miners mining was is did had has
recorded reported produced produces producer production output the of by in for
among across all three indexed available these their annual total group please
rank ranking order list sort from to highest lowest most least largest smallest
biggest led topped descending ascending""".split())


def _text(text):
    return " ".join(text.casefold().strip(" ?!.,").split())


def parse_ranking(question):
    q = _text(question)
    years = re.findall(r"\b20\d\d\b", q)
    if len(years) > 1 or (years and years[0] != "2025"):
        return None
    q = re.sub(r"\b2025\b", " ", q)
    products = [name for name in PRODUCTS if re.search(rf"\b{name}\b", q)]
    if len(products) > 1:
        return None
    product = PRODUCTS[products[0]] if products else None
    if products:
        q = re.sub(rf"\b{products[0]}\b", " ", q, count=1)
    q = " ".join(q.split())
    words = set(q.split())
    if words - VOCAB or not words & {"company","companies","miner","miners","who"}:
        return None
    if not words & {"production","produced","produces","producer","output"}:
        return None
    if "highest to lowest" in q or "lowest to highest" in q:
        if q.count("highest") != 1 or q.count("lowest") != 1:
            return None
        direction = "highest" if "highest to lowest" in q else "lowest"
        if words & {"ascending","descending","most","least","largest","smallest","biggest"}:
            return None
    else:
        high = words & {"most","highest","largest","biggest","led","topped","descending"}
        low = words & {"least","lowest","smallest","ascending"}
        if high and low:
            return None
        if not (high or low or words & {"rank","ranking","sort","order"}):
            return None
        direction = "lowest" if low else "highest"
    return product, years[0] if years else None, direction


def resolve_product_reply(query, messages):
    """Resolve only a short answer to the immediately preceding product prompt."""
    if not messages or messages[-1].get("role") != "assistant":
        return None
    prior = messages[-1].get("result") or {}
    if prior.get("clarification_type") != "ranking_commodity":
        return None
    text = _text(query)
    if text in {"yes","ok","okay","all"}:
        return prior.get("question")
    match = re.fullmatch(r"(.+?)(?: (?:in |for )?(20\d\d))?", text)
    if not match or match[1] not in PRODUCTS:
        return None  # A new question should follow the usual conversation flow.
    period = match[2] or prior.get("period")
    suffix = f" in {period}" if period else ""
    return f"Which company had the {prior['ranking_direction']} {match[1]} production{suffix}?"


def company_ranking(query, metadata, docs):
    parsed = parse_ranking(query)
    if parsed is None:
        return None
    product, period, direction = parsed
    if not product or not period:
        return dict(engine="clarification", route="clarification", intent="ranking",
                    clarification_type="ranking_commodity" if not product else "reporting_period",
                    question=query, period=period, ranking_direction=direction,
                    answer=("Which commodity should I use for the ranking?"
                            if not product else "Which reporting period should I use for the ranking?"))

    from src.analytics_data import load_facts
    from src.query_executor import execute_plan
    from src.intelligent_router import format_structured_answer

    companies = sorted({d["company"] for d in docs.values()})
    plan = dict(query=query, intent="ranking", route="structured_analytics",
                companies=companies, commodities=[product], operations=[],
                metrics=["production"], period=period, unit=None, basis=None,
                ranking_direction=direction, requires_llm=False)
    try:
        facts, warnings = load_facts(metadata=metadata)
        # An operation must never stand in for a missing company total.
        groups = [r for r in facts if r["operation"] == "Group"
                  and r["product"] == product and r["metric"] == "production"
                  and r["company"] in companies
                  and r["period"] in {"FY25","2025"}
                  and str(docs.get(r["filename"],{}).get("financial_year")) == period
                  and docs[r["filename"]]["company"] == r["company"]]
        result = execute_plan(plan, groups)
    except (ValueError, OSError, sqlite3.Error, ArithmeticError):
        return dict(route="unsupported", engine="sqlite", intent="ranking",
                    answer="I couldn't verify the group figures. Check the production snapshot.")
    if result["status"] != "success":
        clarify = result["status"] == "clarification"
        message = result.get("message") if clarify else (
            f"I need comparable {period} group production figures from at least two "
            f"companies to rank {product.lower()}. Individual operations are excluded.")
        if warnings:
            message += "\n\n" + "\n".join(warnings)
        return dict(route="clarification" if clarify else "unsupported",
                    engine="sqlite", intent="ranking", answer=message, records=[])
    result["warnings"].extend(warnings)
    return dict(answer=format_structured_answer(result, plan, docs),
                engine="sqlite", route="structured_analytics", intent="ranking",
                query_plan=plan, records=result["records"], unit=result["unit"],
                missing_companies=result["missing_companies"], commodity=product,
                metric="production", period=period, ranking_direction=direction)
