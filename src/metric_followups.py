"""Reconstruct one bounded lookup from the last user request, never from answer prose."""
import re
import sqlite3
from decimal import Decimal, DecimalException

from src.production_lookup import quantity
from src.production_queries import plan
from src.query_router import normalise_query


def lookup_form(query, company):
    """Normalise report-specific quarter labels and forecasting language."""
    text = query.lower().replace("’", "'").strip(" ?.").replace("'s ", " ")
    text = re.sub(r"^show ", "give ", text)
    if company == "Rio Tinto":
        text = re.sub(r"\b(?:december|final|last|fourth) quarter (?:of )?(20\d\d)\b",
                      r"q4 \1", text)
    elif company == "BHP":
        text = re.sub(r"\b(?:june|final|last|fourth) quarter (?:of )?(fy\s*(?:20)?\d\d)\b",
                      r"q4 \1", text)
        text = re.sub(r"\bforecasting for (fy\s*(?:20)?\d\d)\b", r"guidance for \1", text)
    return re.sub(r"\b(in|for) the q4\b", r"\1 q4", text)


def _lookup(previous, company):
    text = lookup_form(previous, company)
    if re.search(r"\b(?:compare|vs|versus|both|except|without|excluding|instead|rather|not)\b", text):
        return
    request = plan(text, company)
    if request and len(request[0]) == 1:
        return (*request[0][0], request[1])


def _unit(text):
    if re.search(r"\b(?:mt|million tonnes?)\b", text):
        return "Mt"
    if re.search(r"\b(?:kt|kilotonnes?)\b", text):
        return "kt"
    if re.search(r"\b(?:tonnes?|t)\b", text):
        return "t"
    return ""


def metric_reply(previous, text, company):
    if not company or len(text.split()) > 28:
        return
    tail = re.sub(r"^(?:and |now |what about |how about )", "", text)
    if company == "Fortescue":
        old = normalise_query(previous)
        if (re.fullmatch(r"(?:(?:what was )?(?:the |that )?(?:figure )?)?(?:one |1 )?"
                         r"(?:financial |fiscal )?year earlier|(?:the )?previous (?:financial |fiscal )?year", tail)
                and re.search(r"\bfy(?:20)?25\b", old)
                and not set(old.split()) - set(("what was the how much did group total for ore mined "
                    "processed in fy25 fy2025 fortescue fmg iron on a 100 basis kt mt").split())):
            metrics = set(old.split()) & {"mined", "processed"}
            if len(metrics) == 1:
                suffix = f" in {_unit(old)}" if _unit(old) else ""
                return f"Fortescue group ore {metrics.pop()} in FY24 on a 100% basis{suffix}?"
        return
    if company not in {"Rio Tinto", "BHP"}:
        return
    context = _lookup(previous, company)
    if not context:
        return
    product, site, basis, metric, period, unit = context
    if metric not in {"production", "third-party shipments", "guidance"}:
        return

    bound = re.fullmatch(r"(?:(?:what was|give|show) )?(?:(?:its|the) )?"
                         r"(upper|lower) (?:limit|bound|end)(?: in (?:tonnes|t|kt|mt|kilotonnes|million tonnes))?"
                         r"(?: this time)?", tail)
    switch = re.fullmatch(r"(?:keep (?:that|the|same) quarter and basis (?:but |and )?)?"
                          r"(?:change|switch) (?:the )?operation to (\w+) and (?:the )?"
                          r"commodity to (.+)", tail)
    if (company == "Rio Tinto" and tail == "bhp" and text.startswith(("what about ", "how about ", "and "))
            and metric == "production" and product == "Copper" and period in {"2025", "Q4 2025"}):
        company, basis, site = "BHP", "reported", "Group"
        period = period.replace("2025", "FY25")
    elif bound and metric == "guidance":
        unit = _unit(tail) or unit
        metric = bound[1] + " limit of guidance"
    elif switch and company == "BHP" and metric == "production":
        if "quarter" in tail and not period.startswith("Q4 "):
            return
        site = switch[1].upper()
        product = {"WAIO": "Iron ore", "BMA": "Steelmaking coal", "NSWEC": "Energy coal"}.get(site)
        if not product or product.lower() != switch[2]:
            return
    elif (company == "Rio Tinto" and product == "Bauxite" and metric == "production"
          and re.fullmatch(r"(?:(?:switch to|use|show) )?third party shipments"
                           r"(?: for the same (?:commodity and )?period)?", tail)):
        metric = "third-party shipments"
    elif metric != "guidance" and re.fullmatch(
            r"(?:(?:use|give|show) )?(?:the )?(?:final quarter|fourth quarter|last quarter|q4)"
            r"(?: of (?:the )?same (?:reporting |financial )?year)?"
            r"(?: keeping (?:the |same )?unit| in (?:kt|mt|tonnes))?", tail):
        period = "Q4 " + period.removeprefix("Q4 ")
        unit = _unit(tail) or unit
    elif metric != "guidance" and re.fullmatch(r"(?:use )?(?:the )?(?:full year|annual figure|whole year)", tail):
        period = period.removeprefix("Q4 ")
    elif re.fullmatch(r"(?:use |in |convert (?:it |that )?to )?(?:tonnes|t|kt|mt|kilotonnes|million tonnes)(?: this time)?", tail):
        unit = _unit(tail)
    else:
        return
    where = "" if site in {"Group", "Western Australia Nickel"} else " at " + site
    ownership = f" on a {basis} basis" if basis else ""
    suffix = f" in {unit}" if unit else ""
    verb = "were" if metric.endswith("shipments") else "was"
    return f"What {verb} {company}'s {product.lower()} {metric}{where} in {period}{ownership}{suffix}?"


def contextual_lookup(query, names, metadata, docs, load):
    """Answer an explicitly requested guidance endpoint or a verified prior-year column."""
    if len(names) != 1:
        return
    company = names[0]
    text = normalise_query(query)
    prior = re.fullmatch(r"fortescue group ore (mined|processed) in fy24 on a 100 basis(?: in (kt|mt))?", text)
    bound = re.search(r"\b(upper|lower) limit of guidance\b", text)
    if not (prior or bound):
        return
    if prior and (company != "Fortescue" or "100%" not in query):
        return
    if bound:
        if company not in {"Rio Tinto", "BHP"}:
            return
        context = _lookup(re.sub(r"\b(?:upper|lower) limit of guidance\b", "guidance", query, flags=re.I), company)
        if not context or context[3] != "guidance":
            return
        product, site, basis, metric, period, unit = context
    else:
        product, site, basis, metric, period = "Iron ore", "Group", "100%", "ore " + prior[1], "FY25"
        unit = _unit(text)
    try:
        facts, _ = load(metadata=metadata)
        matches = [r for r in facts if r["company"] == company and r["period"] == period
                   and r["product"] == product and r["operation"] == site and r["metric"] == metric
                   and (not basis or r["basis"] == basis)]
        row, = matches
        doc = docs[row["filename"]]
        if doc["company"] != company:
            raise ValueError
        unit = unit or row["unit"]
        if prior:
            from src.fortescue import HEADER
            evidence = " ".join(row["evidence"].split())
            match = re.fullmatch(re.escape(HEADER + " | Total " + metric) +
                                 r" (\d+\.\d+) (\d+\.\d+) \d+ \d+\.\d+ \d+ \d+", evidence)
            if (not match or row["page"] != 2 or row["unit"] != "Mt"
                    or Decimal(match[1]) != Decimal(row["amount"])):
                raise ValueError
            raw, period, label = match[2], "FY24", metric + " (wet metric tonnes)"
        else:
            low, high = Decimal(row["amount"]), Decimal(row["upper_bound"])
            if not (low.is_finite() and high.is_finite() and 0 <= low <= high):
                raise ValueError
            raw = row["upper_bound"] if bound[1] == "upper" else row["amount"]
            label = product + " " + bound[1] + " guidance limit"
        value = quantity(raw, row["unit"], unit)
        title = doc.get("title") or row["filename"]
        return dict(engine="sqlite", route="sqlite", answer=(
            f"{company} · {site} · {period} · {label} ({row['basis']}) — **{value} {unit}**"
            f"\n\n**Source** — {title}, page {row['page']}."))
    except (KeyError, ValueError, TypeError, DecimalException, OSError, sqlite3.Error):
        return dict(engine="coverage_guard", route="unsupported",
                    answer="I could not verify the requested period, scope and value from the indexed report.")
