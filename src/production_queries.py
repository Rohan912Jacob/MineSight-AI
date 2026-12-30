"""Bounded, read-only lookups. No generated SQL or implicit row summation."""

from contextlib import closing
from decimal import Decimal
import re
import sqlite3
from src.intent_validator import extract_basis
from src.production_store import DB, RIO, signature
from src.production_lookup import clean, quantity

PRODUCTS = {
    "recycled aluminium": "Recycled aluminium",
    "primary aluminium": "Primary aluminium",
    "alumina": "Alumina",
    "bauxite": "Bauxite",
    "borates": "Borates (B2O3 content)",
    "titanium dioxide slag": "Titanium dioxide slag",
    "lithium carbonate equivalent": "Lithium carbonate equivalent",
    "lce": "Lithium carbonate equivalent",
    "steelmaking coal": "Steelmaking coal",
    "energy coal": "Energy coal",
    "iron ore": "Iron ore",
    "copper": "Copper",
    "nickel": "Nickel",
}
OPS = {
    "waio": "WAIO",
    "samarco": "Samarco",
    "nswec": "NSWEC",
    "bma": "BMA",
    "escondida": "Escondida",
    "antamina": "Antamina",
    "pampa norte": "Pampa Norte",
    "carajas": "Carajás",
    "copper south australia": "Copper South Australia",
}
DEFAULT = {
    "Energy coal": "NSWEC",
    "Steelmaking coal": "BMA",
    "Nickel": "Western Australia Nickel",
}
SAFE = set(
    (
        "bhp group rio tinto riotinto what is was were did give me the how many much "
        "produce produced production produce output volumes volume of at for in and or "
        "share total compare comparison versus vs using detailed table row rows standard "
        "reported annual full year q4 both 100 basis percent on a kt mt t content figure "
        "range guidance growth yoy change fell more percentage terms declines decline "
        "which faster higher lower increased decreased by their 2025 2026 third party "
        "shipments shipment b2o3 to please state calendar as consolidated"
    ).split()
)


def ownership_request(question):
    """Canonicalise only a single BHP iron ore operation and FY period."""
    q = re.sub(r"\s+", " ", question.casefold().replace("’", "'")).strip(" ?.").replace("bhp's", "bhp")
    if not re.search(r"\b(?:100\s*(?:%|percent\b|per cent\b)|full (?:ownership|basis))", q):
        return None
    if len(re.findall(r"\b(?:waio|samarco)\b", q)) != 1:
        return None
    if len(re.findall(r"\b(?:fy\s*(?:20)?\d\d|20\d\d)\b", q)) != 1:
        return None
    if not re.search(r"\bfy\s*(?:20)?25\b", q):
        return None
    q = re.sub(r"\b(?:fourth|last|final|june) quarter (?:of )?", "q4 ", q)
    q = re.sub(r"\bfull ownership(?: (?:figure|basis|volume|output))?\b|\bfull basis\b",
               "100% basis", q)
    q = re.sub(r"\b100\s*per cent\b", "100%", q)
    q = re.sub(r"\baccording to bhp\b", "bhp", q)
    q = re.sub(r"^(?:convert|express) ", "give ", q)
    if "iron ore" not in q:
        q = re.sub(r"\b(waio|samarco)\b", r"\1 iron ore", q)
    return q


def plan(question, company):

    if company == "BHP":
        question = ownership_request(question) or question
    requested_basis = extract_basis(question)

    # Handle explicitly excluded 100% ownership.

    excluded_full = re.search(
        r"\b(?:excluding|exclude|without|"
        r"instead of|rather than|not|except)\s+"
        r"(?:(?:using|on|the|a|an|its)\s+)*"
        r"100\s*(?:%|percent\b|per cent\b)"
        r"(?:\s+basis)?",
        question,
        re.IGNORECASE
    )

    if excluded_full:

        # Only resolve a supported explicit alternative.
        if company != "BHP" or requested_basis != "reported":
            return None

        question = (
            question[:excluded_full.start()]
            + " "
            + question[excluded_full.end():]
        )

    q = clean(question)
    q = re.sub(r"\bfy\s*(?:20)?(25|26)\b", r"20\1", q)
    q = re.sub(r"\b(kilotonnes?|thousand tonnes)\b", "kt", q)
    q = re.sub(r"\bmillion tonnes\b", "mt", q)
    q = re.sub(r"\btonnes\b", "t", q)
    q = re.sub(r"\baluminum\b", "aluminium", q)

    def has(pattern):
        return bool(re.search(r"\b(?:" + pattern + r")\b", q))

    years = set(re.findall(r"\b20\d\d\b", q))
    if len(years) != 1 or not years <= {"2025", "2026"}:
        return
    year = years.pop()
    bhp = company == "BHP"
    if bhp and (
        has("calendar") or not re.search(r"\bfy\s*(?:20)?2[56]\b", question, re.I)
    ):
        return
    if not bhp and re.search(r"\bfy\s*\d", question, re.I):
        return
    quarter = has("q4")
    if quarter and has("annual|full year"):
        return
    period = ("Q4 " if quarter else "") + ("FY" + year[-2:] if bhp else year)
    products = [p for p in PRODUCTS if has(p)]
    ops = [o for o in OPS if has(o)]
    if not products or len(set(PRODUCTS[p] for p in products)) != len(products):
        return
    if set(q.split()) - SAFE - set(" ".join(products + ops).split()):
        return
    if has("b2o3") and products != ["borates"]:
        return
    if has("share") and (bhp or has("copper")):
        return
    units = set(re.findall(r"\b(kt|mt|t)\b", q))
    if len(units) > 1:
        return
    unit = {"kt": "kt", "mt": "Mt", "t": "t"}.get(next(iter(units), ""))
    guide = has("range|guidance")
    change = has("growth|yoy|fell|declines?|increased|decreased|change")
    ships = has("shipments?")
    actual = has("production|produce|produced|output|volumes?|figure")
    if not (guide or change or ships or actual):
        return
    if guide and has("compare|versus|vs") and actual:
        return
    if (
        sum((guide, change, ships)) > 1
        or (quarter and (guide or change))
        or (change and unit)
    ):
        return
    if change and has("range"):
        return
    if year == "2026" and not guide:
        return
    full = has("100")
    if full and (not bhp or not re.search(r"100\s*(%|percent\b)", question, re.I)):
        return
    consolidated = has("consolidated")
    if consolidated and (
        company != RIO or products != ["copper"] or ops
        or requested_basis != "consolidated" or has("reported|standard|share|100")
    ):
        return
    if has("basis") and not (full or consolidated or has("standard|reported")):
        return
    if has("percent") and not full and not change:
        return
    if has("third party") and not ships:
        return
    if ships and (bhp or products != ["bauxite"] or not has("third party")):
        return
    if len(products) > 1 and (ops or not change):
        return
    if len(ops) > 1 and (not bhp or len(products) != 1 or full):
        return
    if has("or") and not change:
        return
    if has("higher|lower|more|faster") and not change:
        return
    metrics = ["guidance" if guide else "growth" if change else "production"]
    if ships:
        metrics = (["production"] if actual else []) + ["third-party shipments"]
    bases = (
        ["reported", "100%"]
        if full and has("reported|standard")
        else ["100%" if full else "reported"]
    )
    requests = []
    for key in products:
        product = PRODUCTS[key]
        names = [OPS[o] for o in ops] or [
            DEFAULT.get(product, "Group") if bhp else "Group"
        ]
        for op in names:
            for basis in bases:
                for metric in metrics:
                    selected_basis = basis if bhp else ("consolidated" if consolidated else None)
                    requests.append((product, op, selected_basis, metric, period))
    if len(requests) == 1 and has("both|compare|versus|vs|comparison"):
        return
    return requests, unit


def render(db, requests, unit, company, doc):
    lines = []
    changes = []
    pages = set()
    for product, op, basis, metric, period in requests:
        matches = db.execute(
            """SELECT * FROM facts WHERE company=? AND filename=? AND
            product=? AND operation=? AND (? IS NULL OR basis=?) AND metric=? AND period=?""",
            (company, doc["filename"], product, op, basis, basis, metric, period),
        ).fetchall()
        if (not matches and company == "BHP" and len(requests) == 1
                and product == "Iron ore" and op in {"WAIO", "Samarco"}
                and metric == "production" and period == "Q4 FY25" and basis == "100%"):
            return (f"The structured snapshot has no verified {period} iron ore production "
                    f"figure for {op} on a 100% basis. The reported share and annual "
                    "volume cannot substitute for that quarter.")
        if len(matches) != 1:
            return None
        r = matches[0]
        pages.add(r["page"])
        label = (
            product
            if op == "Group" or op.startswith(product + " ")
            else f"{product} · {op}"
        )
        if op.startswith(product + " "):
            label = op
        if metric == "growth":
            n = Decimal(r["amount"])
            value = f"{n:+f}% YoY"
            changes.append((n, label))
        else:
            dest = unit or r["unit"]
            value = quantity(r["amount"], r["unit"], dest)
            if r["upper_bound"] is not None:
                value += "–" + quantity(r["upper_bound"], r["unit"], dest)
            value += " " + dest
        lines.append(
            f"| {label} | {period} | {metric} | {r['basis']} | {value} | p. {r['page']} |"
        )
    summary = ""
    if len(changes) > 1:
        lo, hi = min(changes), max(changes)
        if len({v for v, _ in changes}) != len(changes):
            summary = "Some selected rows have the same percentage change."
        elif hi[0] <= 0:
            summary = lo[1] + " recorded the largest percentage decline."
        else:
            summary = hi[1] + " recorded the largest percentage increase."
    if len(lines) == 1:
        body = f"{label} · {period} · {metric} ({r['basis']}) — **{value}**"
    else:
        body = (
            "| Item | Period | Metric | Basis | Value | Source |\n|---|---|---|---|---:|---|\n"
            + "\n".join(lines)
        )
    cite = (
        f"Source: {company} · {doc['title']} ({doc['original_filename']}), "
        + ", ".join(f"page {p}" for p in sorted(pages))
        + "."
    )
    return "\n\n".join(x for x in [body, summary, cite] if x)


def answer(question, names, rows, docs, path=DB):
    if len(names) != 1 or names[0] not in ("BHP", RIO) or not path.is_file():
        return
    selected = [d for d in docs.values() if d["company"] == names[0]]
    if len(selected) != 1 or str(selected[0]["financial_year"]) != "2025":
        return
    request = plan(question, names[0])
    if not request:
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if db.execute("SELECT digest FROM snapshot").fetchone()[0] != signature(rows):
            return
        return render(db, *request, names[0], selected[0])
