"""Read supported production columns from two specific 2025 report layouts."""
from decimal import Decimal
import re
import unicodedata

import pymupdf

from src.document_manager import report_path
from src.query_router import normalise_query

BHP = "bhp_2025.pdf"
RIO = "Rio Tinto"
OPERATIONS = {
    "escondida": "Copper", "antamina": "Copper", "pampa norte": "Copper",
    "carajas": "Copper", "south australia": "Copper", "waio": "Iron ore",
    "samarco": "Iron ore", "pilbara": "Iron ore", "nswec": "Energy coal",
    "bma": "Steelmaking coal",
}
PRODUCTS = ["Copper", "Iron ore", "Energy coal", "Steelmaking coal", "Nickel",
            "Aluminium", "Alumina", "Bauxite"]
SCALE = {"Mt": 1000000, "kt": 1000, "t": 1}
NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"


def clean(text):
    return normalise_query("".join(c for c in unicodedata.normalize("NFD", text)
                                   if not unicodedata.combining(c)))


def quantity(raw, source, target, precision=None):
    value = Decimal(raw.replace(",", "")) * SCALE[source] / SCALE[target]
    if precision is not None:
        return f"{value:,.{precision}f}"
    formatted = f"{value:,f}"
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    if "." not in formatted and source == target and "." in raw:
        formatted += ".0"
    return formatted


def bhp_field(rows, product, operation, full, column):
    """Only accept one matching row and one complete, explicitly labelled field."""
    matches = []
    for row in rows:
        if (row.get("filename") != BHP or row.get("content_type") != "table"
                or row.get("page_number") != 1 or row.get("table_number") != 1
                or row.get("commodity") != product):
            continue
        text = row["text"]
        m = re.search(r"Production:\s*(.*?)\s*\((kt|Mt)\)", text)
        if not m:
            continue
        name, unit = m.groups()
        if ("100% basis" in name.lower()) != full:
            continue
        key = clean(name.split(" (")[0].split(" – ")[-1])
        if key == "copper south australia":
            key = "south australia"
        if operation and operation != key:
            continue
        if not operation and name.split(" – ")[0] != product:
            continue
        fields = re.findall(re.escape(column) + r":\s*(.*?)(?=\.(?:\s|$)|$)", text)
        if len(fields) != 1:
            return None
        matches.append((name, fields[0], unit))
    if len(matches) != 1:
        return None
    name, raw, unit = matches[0]
    if column.endswith("v FY24"):
        if not re.fullmatch(r"\(?[+-]?\d+(?:\.\d+)?%\)?", raw):
            return None
        raw = raw.replace("(", "-").replace(")", "")
    return name, raw, unit


def rio_field(doc, product, metric, share, column):
    """Read the executive table, or the detailed equity table for Pilbara."""
    with pymupdf.open(report_path(doc)) as pdf:
        first = " ".join(pdf[0].get_text().split())
        if ("Rio Tinto releases fourth quarter 2025 production results" not in first
                or "Q4 2025 vs Q4 2024 2025 vs 2024 2025 guidance" not in first):
            return None
        if share:
            if pdf.page_count < 25 or column not in ("annual", "quarter"):
                return None
            text = " ".join(pdf[24].get_text().split())
            if not text.startswith("Rio Tinto share of production Rio Tinto interest "
                                   "Q4 2024 Q1 2025 Q2 2025 Q3 2025 Q4 2025 2024 2025 "):
                return None
            title = "Pilbara iron ore " + metric
            pattern = re.escape(title + " ('000 tonnes)") + (rf" ({NUMBER})(?=\s|$)" * 7)
            hits = re.findall(pattern, text)
            if len(hits) == 1:
                return title + " (Rio Tinto share)", hits[0][6 if column == "annual" else 4], "kt", 25
            return None
    heading = {"Copper": "Copper (consolidated basis)", "Bauxite": "Bauxite",
               "Alumina": "Alumina", "Aluminium": "Aluminium4",
               "Iron ore": f"Pilbara iron ore {metric} (100% basis)"}.get(product)
    if not heading:
        return None
    pattern = (re.escape(heading) + rf" (kt|Mt) ({NUMBER}) (?:[+-]?\d+|—) % "
               rf"({NUMBER}) ([+-]?\d+|—) % (?:({NUMBER} - {NUMBER})(?=\s|$)|NA|[>~]\S+)")
    hits = re.findall(pattern, first)
    if len(hits) != 1:
        return None
    unit, quarter, annual, growth, guidance = hits[0]
    raw = dict(annual=annual, quarter=quarter, growth=growth + "%", guidance=guidance)[column]
    if product in ("Aluminium", "Alumina", "Bauxite"):
        heading = heading.replace("Aluminium4", "Primary aluminium") + " (Rio Tinto share)"
    return heading, raw, unit, 1


def lookup(query, names, rows, docs):
    """Decline unrecognised qualifiers, unsupported years and ambiguous scopes."""
    if not names or not set(names) <= {"BHP", RIO}:
        return None
    q = clean(query)
    q = re.sub(r"\bsouth australian\b", "south australia", q)
    q = re.sub(r"\baluminum\b", "aluminium", q)
    q = re.sub(r"\bfy\s*(?:20)?(25|26)\b", r"20\1", q)
    q = re.sub(r"\bfourth quarter\b", "q4", q)
    q = re.sub(r"\b(?:thousand tonnes|kilotonnes)\b", "kt", q)
    q = re.sub(r"\bmillion tonnes\b", "mt", q)
    q = re.sub(r"\btonnes\b", "t", q)

    def has(pattern):
        return bool(re.search(r"\b(?:" + pattern + r")\b", q))

    years = set(re.findall(r"\b20\d\d\b", q))
    if len(years) != 1 or not years <= {"2025", "2026"}:
        return None
    year = next(iter(years))
    ops = {op for op in OPERATIONS if has(op)}
    products = {p for p in PRODUCTS if has(p.lower())} | {OPERATIONS[o] for o in ops}
    if len(products) != 1 or not has(r"production|produce[ds]?|output|volumes?|figure|"
                                     r"guidance|range|growth|shipments?|came from"):
        return None
    product = products.pop()
    both = len(names) == 2
    if both:
        if not ((product == "Copper" and not ops) or ops == {"waio", "pilbara"}):
            return None
    elif len(ops) > 1 or (ops and (("pilbara" in ops) != (RIO in names))):
        return None
    if RIO in names and product == "Iron ore" and "pilbara" not in ops:
        return None
    full, share = has("100"), has("share|attributable|equity")
    if full and not re.search(r"100\s*(?:%|percent\b)", query, re.I):
        return None
    if full and (not ops or not ops <= {"waio", "bma", "pilbara"}):
        return None
    if share and (full or both or ops != {"pilbara"}):
        return None
    if has("calendar") and "BHP" in names or has("consolidated") and names != [RIO]:
        return None
    if has("consolidated") and product != "Copper":
        return None
    shipments = has("shipments?")
    if shipments and (ops != {"pilbara"} or has("production|output|produce")):
        return None
    metric = "shipments" if shipments else "production"
    guidance, quarter, growth = has("guidance|range"), has("q4"), has("growth|yoy")
    if sum((guidance, quarter, growth)) > 1 or quarter and has("annual|full year"):
        return None
    if has("basis") and not (full or share or has("consolidated")):
        return None
    if year == "2026" and (not guidance or RIO in names):
        return None
    versus = guidance and has("compare|compared|versus|vs")
    if versus and (year != "2025" or both):
        return None
    if has("faster") and not growth:
        return None
    if has("actual") and guidance and not has("compare|compared|versus|vs"):
        return None
    if not both and not versus and has("compare|compared|versus|vs|faster"):
        return None
    units = set(re.findall(r"\b(?:mt|kt|t)\b", q))
    if len(units) > 1 or growth and units:
        return None
    target = {"mt": "Mt", "kt": "kt", "t": "t"}.get(next(iter(units), ""))
    precision = 3 if has("three decimals|3 decimals") else None
    # Unknown nouns, other mines and additional dates must not become group totals.
    allowed = ("bhp group rio tinto riotinto 2025 2026 annual calendar full year q4 actual "
               "what how much many did do was were is are give state the for from came of at "
               "in on a an kt mt t production produce produced output amount volume volumes "
               "figure figures shipments shipment guidance range growth yoy compare compared "
               "with to which had faster its their reviews and or versus vs please operations "
               "operation 100 basis own share attributable equity consolidated three 3 decimals").split()
    if set(q.split()) - set(allowed + product.lower().split() + " ".join(ops).split()):
        return None

    column = "guidance" if guidance else "quarter" if quarter else "growth" if growth else "annual"
    labels = {"guidance": "Guidance - FY" + year[-2:] + "e",
              "annual": "Full year performance - FY25", "quarter": "Quarter performance - Q4 FY25",
              "growth": "Full year performance - v FY24"}
    answers, citations, rates = [], [], {}
    for company in names:
        options = [d for d in docs.values() if d["company"] == company]
        if len(options) != 1 or options[0]["financial_year"] != 2025:
            return None
        doc = options[0]
        bhp = company == "BHP"
        if bhp and doc["filename"] != BHP:
            return None
        operation = next(iter(ops - {"pilbara"}), None)

        def read(field):
            if bhp:
                found = bhp_field(rows, product, operation, full, labels[field])
                return (*found, 1) if found else None
            return rio_field(doc, product, metric, share, field)

        found = read(column)
        if not found:
            return None
        title, raw, unit, page = found
        dest = target or ("Mt" if share else unit)
        period = ("Q4 " if quarter else "") + ("FY" + year[-2:] if bhp else year)
        if both:
            period += " ended " + ("30 June " if bhp else "31 December ") + year
        if growth:
            if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?%", raw):
                return None
            rates[company] = Decimal(raw[:-1])
            value = f"{rates[company]:+f}% YoY"
        elif guidance:
            bounds = re.fullmatch(rf"({NUMBER})\s*[-–—]\s*({NUMBER})", raw)
            if not bounds:
                return None
            low, high = [quantity(x, unit, dest) for x in bounds.groups()]
            lo, hi = [Decimal(x.replace(",", "")) for x in (low, high)]
            if lo > hi:
                return None
            value = f"guidance {low}–{high} {dest}"
            if versus:
                actual = read("annual")
                if not actual or actual[0] != title or actual[2:] != (unit, page) or not re.fullmatch(NUMBER, actual[1]):
                    return None
                amount = quantity(actual[1], unit, dest)
                n = Decimal(amount.replace(",", ""))
                gap = (f"{n-hi:,f} {dest} above" if n > hi else
                       f"{lo-n:,f} {dest} below" if n < lo else "within")
                value = f"actual {amount} {dest}, {value} ({gap} the range)"
        else:
            if not re.fullmatch(NUMBER, raw):
                return None
            value = quantity(raw, unit, dest, precision) + " " + dest
        if bhp and product.lower() not in title.lower():
            title += " · " + product.lower()
        if bhp or product != "Iron ore":
            title += " production"
        rank = len(answers) + 1
        answers.append(f"{company} · {title} · {period} — **{value}** [{rank}]")
        citations.append(f"[{rank}] {company} · {doc['title']} ({doc['original_filename']}), "
                         f"page {page}" + (", table 1." if bhp else "."))
    if both:
        answers.append("The reporting periods differ.")
        if growth:
            answers.append("Growth was equal." if len(set(rates.values())) == 1 else
                           max(rates, key=rates.get) + " had faster year-on-year growth.")
    return "\n\n".join(answers + citations)
