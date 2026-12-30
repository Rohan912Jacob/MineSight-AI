"""Bounded annual arithmetic on validated report facts. No model calls."""
from decimal import Decimal, DecimalException, ROUND_HALF_UP
import re
import sqlite3
import unicodedata

from src.analytics_data import convert, fmt, load_facts
from src.query_router import normalise_query


def clean(text):
    text = unicodedata.normalize("NFKD", text)
    return normalise_query("".join(c for c in text if not unicodedata.combining(c)))


def operation(text):
    if "guidance" in text.split():
        if re.search(r"\b(midpoint|mid point|middle)\b", text):
            return "midpoint"
        if re.search(r"\b(width|wide|spread|span)\b", text):
            return "width"
        if "copper" not in text.split() and re.search(r"\b(above|below|from|exceed)\b", text):
            if re.search(r"\b(bottom|lower|floor|minimum)\b", text):
                return "lower_gap"
            if re.search(r"\b(top|upper|ceiling|maximum)\b", text):
                return "upper_gap"
    if "shipments" in text and re.search(r"\b(percentage|percent|proportion|share)\b", text):
        if "iron bridge" in text or "hematite" in text:
            return "shipment_share"
    if "aluminium" in text and re.search(r"\b(exceed|difference|more|less|minus)\b", text):
        return "difference"
    if "copper" in text.split():
        if re.search(r"\b(remained|remains|remaining|left|subtracting|minus)\b", text):
            return "remainder"
        if re.search(r"\b(sum|combined|together)\b", text) and not re.search(
                r"\b(percent|percentage|share|proportion|contribution|contribute)\b", text):
            return "sum"
    return None


def require(condition, message):
    if not condition:
        raise ValueError(message)


def single(rows):
    require(len(rows) == 1, "I need exactly one verified record for each input. Check the scope and basis.")
    return rows[0]


def quantity(row, unit, field="amount"):
    value = convert(row[field], row["unit"], unit)
    require(value.is_finite() and value >= 0, "The source contains an invalid quantity.")
    return value


# Explicit product, operation, and reporting basis for each supported interval.
INTERVALS = {
    "BHP": {
        "waio": ("Iron ore", "WAIO", "reported"),
        "steelmaking coal": ("Steelmaking coal", "BMA", "reported"),
        "energy coal": ("Energy coal", "NSWEC", "reported"),
        "copper": ("Copper", "Group", "reported"),
    },
    "Rio Tinto": {
        "lithium carbonate equivalent": ("Lithium carbonate equivalent", "Group", "Rio share"),
        "copper": ("Copper", "Group", "consolidated"),
        "bauxite": ("Bauxite", "Group", "Rio share"),
    },
}


def interval(text, rows, company, op, unit):
    options = INTERVALS.get(company, {})
    text = re.sub(r"\blce\b", "lithium carbonate equivalent", text)
    key = single([k for k in options if re.search(rf"\b{k}\b", text)])
    product, site, basis = options[key]
    if "fullbasis" in text.split():
        require(company == "BHP" and site in {"WAIO", "BMA"} and "reported" not in text.split(),
                "Please specify one supported guidance basis.")
        basis = "100%"
    elif site in {"WAIO", "BMA"}:
        require("reported" in text.split(), "Should I use reported or 100% guidance?")
    if "consolidated" in text.split():
        require(basis == "consolidated", "I cannot verify that consolidated interval.")
    require(not (op == "width" and re.search(r"\b(midpoint|middle)\b", text))
            and not (op == "midpoint" and re.search(r"\b(width|wide|span|spread)\b", text))
            and not (op == "lower_gap" and re.search(r"\b(upper|maximum|ceiling|top)\b", text)),
            "Please request one guidance calculation at a time.")
    if site == "WAIO":
        text = text.replace("iron ore", "")
    extra = set(text.replace(key, "").split()) - set((
        "what was is the of for how wide width spread span midpoint mid point middle "
        "calculate find give me please range guidance interval annual production output "
        "reported fullbasis basis consolidated on a its in as from by did land finish "
        "above below bottom lower end bound floor minimum top upper ceiling maximum "
        "far much many exceed actual gap to between and"
    ).split())
    require(not extra, "Please ask for one guidance calculation with a single reporting basis.")
    scoped = [r for r in rows if (r["product"], r["operation"], r["basis"]) == (product, site, basis)]
    g = single([r for r in scoped if r["metric"] == "guidance"])
    unit = unit or g["unit"]
    require(g["upper_bound"] is not None, "Both guidance bounds are required.")
    lo, hi = quantity(g, unit), quantity(g, unit, "upper_bound")
    require(lo <= hi, "The reported guidance interval is inverted.")
    if op == "width":
        return "Guidance width", f"{fmt(hi)} − {fmt(lo)}", hi - lo, unit, [g]
    if op == "midpoint":
        return "Calculated guidance midpoint", f"({fmt(lo)} + {fmt(hi)}) ÷ 2", (lo + hi) / 2, unit, [g]
    actual = single([r for r in scoped if r["metric"] == "production"])
    value = quantity(actual, unit)
    edge = lo if op == "lower_gap" else hi
    direction = "above" if value > edge else "below" if value < edge else "at"
    label = f"Production {direction} the {'lower' if op == 'lower_gap' else 'upper'} guidance bound"
    return label, f"|{fmt(value)} − {fmt(edge)}|", abs(value - edge), unit, [actual, g]


def copper(text, rows, op, unit):
    unit = unit or "kt"
    rows = [r for r in rows if r["product"] == "Copper" and r["metric"] == "production"
            and r["basis"] == "reported" and r["page"] == 1]
    total = single([r for r in rows if r["operation"] == "Group"])
    sites = []
    positions = {}
    original = text
    minus = re.search(r"\bminus\b", original)
    for row in rows:
        if row["operation"] == "Group":
            continue
        pattern = rf"\b{re.escape(clean(row['operation']))}\b"
        count = len(re.findall(pattern, text))
        require(count <= 1, "Please list each operation once.")
        if count:
            positions[row["operation"]] = re.search(pattern, original).start()
            sites.append(row)
            text = re.sub(pattern, " ", text)
    allowed = set(("how much what of the group copper production output reported remained after "
                   "subtracting and answer in was is remains remaining left minus excluding from "
                   "combined together sum total calculate find for at by did produce please give me "
                   "operations annual volume were").split())
    require(not set(text.split()) - allowed,
            "Please specify only the reported copper operations and requested calculation.")
    require(bool(sites) and (op != "sum" or len(sites) >= 2), "Please name the operations to include.")
    # The FY25 BHP summary lists disjoint components. Verify reconciliation before adding them.
    names = [r["operation"] for r in rows]
    require(len(names) == len(set(names)) and len({r["filename"] for r in rows}) == 1,
            "The operation records are duplicated or from different reports.")
    group = quantity(total, unit)
    require(sum(quantity(r, unit) for r in rows if r != total) == group,
            "The reported operations do not reconcile to the company total.")
    sites.sort(key=lambda r: positions[r["operation"]])
    values = [quantity(r, unit) for r in sites]
    if minus and positions[sites[0]["operation"]] < minus.start():
        require(len(sites) == 2 and positions[sites[1]["operation"]] > minus.end()
                and original.count("minus") == 1,
                "Please specify one operation on each side of minus.")
        a, b = values
        return ("Signed copper difference", f"{fmt(a)} − {fmt(b)}", a - b, unit, sites)
    if op == "remainder":
        require(re.search(r"\b(remained|remains|remaining|left|minus)\b", original),
                "Please specify the total to subtract from.")
    parts = " + ".join(map(fmt, values))
    if op == "sum":
        return "Combined copper production", parts, sum(values), unit, sites
    return ("Remaining copper production", f"{fmt(group)} − ({parts})",
            group - sum(values), unit, [total] + sites)


def aluminium(text, rows, unit):
    unit = unit or "kt"
    require(text.count("primary") == text.count("recycled") == 1 and
            not set(text.split()) - set(("by how many much did primary aluminium output exceed its "
            "recycled what was the difference between and production in of more less than minus "
            "annual calculate produce").split()), "Please specify primary and recycled aluminium only.")
    pair = [single([r for r in rows if r["product"] == product and r["metric"] == "production"
                    and r["operation"] == "Group" and r["basis"] == "Rio share"])
            for product in ("Primary aluminium", "Recycled aluminium")]
    a, b = [quantity(r, unit) for r in pair]
    trend = "above" if a > b else "below" if a < b else "equal to"
    return (f"Primary aluminium {trend} recycled aluminium", f"|{fmt(a)} − {fmt(b)}|",
            abs(a-b), unit, pair)


def shipment_share(text, rows, metadata):
    require(("iron bridge" in text) != ("hematite" in text) and
            not set(text.split()) - set(("what percentage percent proportion share of group "
            "shipments came from iron bridge concentrate hematite round to two decimal places "
            "was total annual ore did account for fullbasis basis on a").split()),
            "Please specify one component of total group shipments on a 100% basis.")
    row = single([r for r in rows if r["product"] == "Iron ore" and r["operation"] == "Group"
                  and r["basis"] == "100%" and r["metric"] == "shipments" and r["page"] == 2])
    total = quantity(row, "Mt")
    pattern = (r"total shipments of ([\d.]+)\s*Mt in FY25[^.]{0,100}?"
               r"including ([\d.]+)\s*Mt of Hematite and ([\d.]+)\s*Mt of Iron Bridge Concentrate")
    hits = {m for chunk in metadata if chunk.get("filename") == row["filename"]
            and chunk.get("page_number") == 2
            for m in re.findall(pattern, " ".join(chunk.get("text", "").split()), re.I)}
    reported, hematite, bridge = map(Decimal, single(list(hits)))
    require(total > 0 and reported == total == hematite + bridge,
            "The shipment breakdown does not reconcile to the group total.")
    label, value = ("Iron Bridge concentrate", bridge) if "iron bridge" in text else ("Hematite", hematite)
    pct = (value * 100 / total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return (label + " share of group shipments (wet metric tonnes)",
            f"{fmt(value)} Mt ÷ {fmt(total)} Mt × 100", pct, "%", [row])


def derive(query, company, facts, metadata, docs, op):
    text = clean(re.sub(r"\b100\s*(?:%|per cent\b|percent\b)", " fullbasis ", query, flags=re.I))
    text = re.sub(r"\b(?:bhp|rio tinto|riotinto|fortescue|fmg)\b", " ", text)
    text = re.sub(r"\bfy\s*(?:20)?(\d\d)\b", r"fy\1", text)
    years = set(re.findall(r"\b(?:fy\d\d|20\d\d)\b", text))
    require(len(years) == 1, "Please specify one annual reporting period.")
    period = years.pop().upper()
    if company != "Rio Tinto" and period in {"2025", "2026"}:
        period = "FY" + period[-2:]
    text = re.sub(r"\b(?:fy\d\d|20\d\d)\b", " ", text)
    text = re.sub(r"\bmillion tonnes?\b", "mt", text)
    text = re.sub(r"\bkilotonnes?\b", "kt", text)
    units = set(re.findall(r"\b(?:mt|kt)\b", text))
    require(len(units) <= 1, "Please choose either kt or Mt.")
    unit = {"mt": "Mt", "kt": "kt"}.get(next(iter(units), None))
    text = " ".join(re.sub(r"\b(?:mt|kt)\b", " ", text).split())
    rows = [r for r in facts if r["company"] == company and r["period"] == period]
    require(not re.search(r"\b(?:percentage|percent|share)\b", text) or op == "shipment_share",
            "Please specify a volume calculation.")
    if op in {"width", "midpoint", "upper_gap", "lower_gap"}:
        result = interval(text, rows, company, op, unit)
    elif op == "shipment_share":
        require(company == "Fortescue" and period == "FY25" and not unit,
                "Only the FY25 Fortescue group shipment percentage is supported.")
        result = shipment_share(text, rows, metadata)
    elif op == "difference":
        require(company == "Rio Tinto", "The aluminium comparison requires Rio Tinto data.")
        result = aluminium(text, rows, unit)
    else:
        require(company == "BHP" and period == "FY25", "This operation breakdown requires BHP FY25 data.")
        result = copper(text, rows, op, unit)
    label, expression, value, unit, used = result
    row = used[0]
    filename = row["filename"]
    require(all(r["filename"] == filename for r in used) and
            docs.get(filename, {}).get("company") == company, "I cannot verify a single source report.")
    title = docs[filename].get("title") or filename
    pages = ", ".join(str(page) for page in sorted({r["page"] for r in used}))
    scopes = ", ".join(dict.fromkeys(
        r["product"] if r["operation"] == "Group" else r["operation"] for r in used))
    shown = f"{value:.2f}%" if unit == "%" else f"{fmt(value)} {unit}"
    answer = (f"**{label}** — **{shown}**\n\n"
              f"{company} · {period} · {scopes} · {row['basis']} basis\n\n"
              f"**Calculation**\n\n{expression} = **{shown}**\n\n"
              f"**Source** — {title}, p. {pages}")
    if label == "Signed copper difference":
        op = "signed_difference"
    return dict(answer=answer, engine="analytical_calculation", route="calculation",
                calculation=op, period=period, records=[], inputs=used,
                calculated_value=str(value), unit=unit)


def derived_response(query, names, metadata, docs):
    """Run only for supported arithmetic families before generic lookups."""
    text = clean(query)
    op = operation(text)
    if not op or len(names) != 1 or text.startswith(("why ", "explain ")):
        return None
    if op in {"sum", "remainder"} and names != ["BHP"]:
        return None
    if op == "sum" and ("%" in query or re.search(r"\b(rank|which|most|growth|highest|lowest)\b", text)):
        return None
    if op in {"sum", "remainder"} and not re.search(
            r"\b(escondida|antamina|carajas|pampa norte|copper south australia)\b", text):
        return None
    try:
        facts, warnings = load_facts(metadata=metadata)
        result = derive(query, names[0], facts, metadata, docs, op)
        if warnings:
            result["answer"] += "\n\n" + "\n\n".join(warnings)
        return result
    except ValueError as error:
        return dict(answer=str(error), route="clarification", engine="clarification")
    except (DecimalException, OSError, sqlite3.Error, TypeError, KeyError):
        return dict(answer="I could not verify the calculation inputs in the current snapshot.",
                    route="unsupported", engine="coverage_guard")
