"""Read-only dashboard data. One observation per company, scope, metric and period."""

from contextlib import closing
from decimal import Decimal
import hashlib
import re
import sqlite3
from pathlib import Path

import pymupdf

from src.production_store import DB, RIO, NUM, report_path, signature

VIEWS = {
    "Annual production": ("production", "annual"),
    "Q4 production": ("production", "quarter"),
    "Annual growth": ("growth", "annual"),
    "2025 vs guidance": ("guidance", "annual"),
    "2026 guidance": ("guidance", "next"),
    "Annual shipments": ("shipments", "annual"),
    "Annual ore mined": ("ore mined","annual"),
    "Q4 ore mined": ("ore mined","quarter"),
    "Annual ore processed": ("ore processed","annual"),
    "Q4 ore processed": ("ore processed","quarter"),
    "Q4 shipments": ("shipments", "quarter"),
}


def rio_details(doc):
    """Read additional rows from the heading-checked 2025 executive summary."""
    path = report_path(doc)
    if hashlib.sha256(path.read_bytes()).hexdigest() != doc["document_id"]:
        raise ValueError("Rio Tinto PDF differs from its registration.")
    with pymupdf.open(path) as pdf:
        page = " ".join(pdf[0].get_text().split())
    if (
        "Rio Tinto releases fourth quarter 2025 production results" not in page
        or "Q4 2025 vs Q4 2024 2025 vs 2024 2025 guidance" not in page
    ):
        raise ValueError("Cannot verify the Rio Tinto executive table.")
    labels = [
        (
            "Copper (consolidated basis)",
            "Copper",
            "Group",
            "consolidated",
            "production",
        ),
        (
            "Pilbara iron ore production (100% basis)",
            "Iron ore",
            "Pilbara",
            "100%",
            "production",
        ),
        (
            "Pilbara iron ore shipments (100% basis)",
            "Iron ore",
            "Pilbara",
            "100%",
            "shipments",
        ),
        ("Alumina", "Alumina", "Group", "Rio share", "guidance"),
        ("Aluminium4", "Primary aluminium", "Group", "Rio share", "guidance"),
    ]
    for label, product, operation, basis, metric in labels:
        pattern = (
            re.escape(label) + rf" (Mt|kt) ({NUM}) [+-]?\d+ % ({NUM}) "
            rf"([+−-]?\d+|—) % (?:(?:({NUM}) - ({NUM}))|NA)(?= |$)"
        )
        found = list(re.finditer(pattern, page))
        if len(found) != 1:
            raise ValueError(f"Cannot identify a unique row for {label}.")
        m = found[0]
        unit, q4, annual, change, low, high = m.groups()
        common = dict(
            company=RIO,
            filename=doc["filename"],
            page=1,
            product=product,
            operation=operation,
            basis=basis,
            evidence=m.group(),
            origin="PDF summary",
        )
        if metric != "guidance":
            for period, qty in [("2025", annual), ("Q4 2025", q4)]:
                yield dict(
                    common,
                    metric=metric,
                    amount=qty,
                    period=period,
                    unit=unit,
                    upper_bound=None,
                )
            if metric == "production" and change != "—":
                yield dict(
                    common,
                    metric="growth",
                    period="2025",
                    unit="%",
                    amount=change.replace("−", "-"),
                    upper_bound=None,
                )
        if low and metric != "shipments":
            yield dict(
                common,
                metric="guidance",
                period="2025",
                unit=unit,
                amount=low,
                upper_bound=high,
            )


def load_facts(path=DB, metadata=None):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(
            "Production snapshot missing. Run python -m src.production_store"
        )
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        digest = db.execute("SELECT digest FROM snapshot").fetchone()
        if metadata is not None and (not digest or digest[0] != signature(metadata)):
            raise ValueError(
                "Index changed. Rebuild with python -m src.production_store"
            )
        facts = [
            dict(row, origin="SQLite") for row in db.execute("SELECT * FROM facts")
        ]
    if not facts:
        raise ValueError("Empty production snapshot.")
    files = {r["filename"] for r in facts if r["company"] == RIO}
    warnings = []
    for filename in files:
        if not re.fullmatch(r"[0-9a-f]{64}\.pdf", filename):
            warnings.append(
                "Unrecognised Rio Tinto report identifier. Only SQLite rows are available."
            )
            continue
        try:
            extra = list(
                rio_details(dict(filename=filename, document_id=filename[:-4]))
            )
            facts.extend(extra)
        except (OSError, ValueError, RuntimeError) as exc:
            warnings.append(f"Only SQLite rows are available. {exc}")
    return facts, warnings


def yr(company, when):
    y = "FY" if company in ("BHP","Fortescue") else "20"
    return ("Q4 " if when == "quarter" else "") + y + ("26" if when == "next" else "25")


def convert(amount, unit, target):
    if unit == "%":
        if target != "%":
            raise ValueError("Growth uses percentages.")
        return Decimal(str(amount))
    scale = {"kt": 1, "Mt": 1000}
    return Decimal(str(amount).replace(",", "")) * scale[unit] / scale[target]


def fmt(value):
    s = f"{value:,f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def observations(facts, view, target="kt"):
    """Join intervals only to production with the same scope and period."""
    metric, when = VIEWS[view]
    if metric == "growth":
        target = "%"

    def key(r):
        return tuple(
            r[k]
            for k in ("company", "filename", "product", "operation", "basis", "period")
        )

    production = {}
    for f in facts:
        if f["metric"] == "production":
            if key(f) in production:
                raise ValueError("Duplicate production rows. Check the report basis.")
            production[key(f)] = f
    result = []
    for f in facts:
        if f["period"] != yr(f["company"], when):
            continue
        if f["metric"] != metric and not (
            metric == "shipments" and f["metric"] == "third-party shipments"
        ):
            continue
        value = convert(f["amount"], f["unit"], target)
        high = actual = None
        status = ""
        source = f"p. {f['page']}"
        detail = f["evidence"]
        if metric == "guidance":
            high = convert(f["upper_bound"], f["unit"], target)
            if value > high:
                raise ValueError("Inverted guidance range.")
            if when == "annual":
                match = production.get(key(f))
                if match is None:
                    continue
                actual = convert(match["amount"], match["unit"], target)
                status = (
                    "Below"
                    if actual < value
                    else "Above" if actual > high else "Within"
                )
                if match["page"] != f["page"]:
                    source += f" · actual p. {match['page']}"
                detail += "\n\nActual\n" + match["evidence"]
        ending = ("30 Jun " if f["company"] in ("BHP","Fortescue") else "31 Dec ") + (
            "2026" if when == "next" else "2025"
        )
        result.append(
            dict(
                f,
                value=value,
                high=high,
                actual=actual,
                status=status,
                display_unit=target,
                ending=ending,
                source=source,
                detail=detail,
                label=f"{f['company']} · {f['operation']} · {f['basis']}",
            )
        )
    return result
