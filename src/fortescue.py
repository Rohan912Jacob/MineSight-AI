"""Fortescue June 2025 operations summary, in million wet metric tonnes."""

import re
from decimal import Decimal
import hashlib
import sqlite3
import pymupdf
from src.document_manager import report_path

FMG = "Fortescue"
HEADER = (
    "Operations summary (M wmt) FY25 FY24 Var (%) Q4 FY25 Vs Q3 FY25 (%) Vs Q4 FY24 (%)"
)
FIELDS = [
    ("Total ore mined", "ore mined", "100%"),
    ("Total ore processed", "ore processed", "100%"),
    ("Total ore shipped", "shipments", "100%"),
    ("Total ore shipped (Fortescue share)", "shipments", "Fortescue share"),
]


def extract(page, filename):
    text = " ".join(page.split())
    if (
        not text.startswith(
            "FORTESCUE | JUNE 2025 QUARTERLY PRODUCTION REPORT Page 2 of 5"
        )
        or text.count(HEADER) != 1
        or "Volumes on a 100 per cent basis, unless stated otherwise." not in text
    ):
        raise ValueError("Unverified Fortescue summary layout.")
    body = text.split(HEADER)[1].split("Hematite C1 cost")[0].strip()
    results = []
    for label, metric, basis in FIELDS:
        m = re.match(
            re.escape(label) + r" (\d+\.\d+) \d+\.\d+ \d+ (\d+\.\d+) \d+ \d+(?= |$)",
            body,
        )
        if not m or Decimal(m[2]) > Decimal(m[1]):
            raise ValueError("Check Fortescue row " + label)
        for period, value in zip(("FY25", "Q4 FY25"), m.groups()):
            results.append(
                (
                    FMG,
                    filename,
                    2,
                    "Iron ore",
                    "Group",
                    basis,
                    metric,
                    period,
                    "Mt",
                    value,
                    None,
                    HEADER + " | " + m.group(),
                )
            )
        body = body[m.end() :].strip()
    if body:
        raise ValueError("Unexpected extra rows in Fortescue summary.")
    return results


def read_report(doc):
    data = report_path(doc).read_bytes()
    if hashlib.sha256(data).hexdigest() != doc["document_id"]:
        raise ValueError("Fortescue PDF differs from registration.")
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if len(pdf) != 5:
            raise ValueError(
                "Expected the five-page Fortescue June 2025 quarterly report."
            )
        return extract(pdf[1].get_text(), doc["filename"])


def answer(q, names, metadata):
    from src.analytics_data import load_facts, observations, fmt

    if FMG not in names or not re.search(
        r"\b(shipments?|shipped|ship|mine[d]?|processed|process|production|produce|output)\b",
        q,
    ):
        return None
    if not set(names) <= {"BHP", "Rio Tinto", FMG}:
        return None
    if re.search(
        r"\b(why|explain|guidance|costs?|forecast|growth|change|revenue|iron bridge|hematite|concentrate|sales|target|prices?|copper|bauxite|nickel|steel|calendar|q[123]|half|h[12])\b",
        q,
    ) or any(
        x not in ("2025", "fy25", "fy2025")
        for x in re.findall(r"\b(?:fy\d+|20\d\d)\b", q)
    ):
        return None
    allowed = set(
        (
            "how much many what was were is the did does give me state compare versus vs "
            "show please report reported fortescue ltd fmg bhp group rio tinto riotinto pilbara and or "
            "iron ore annual quarter q4 full year total tonnes million wet metric mt kt in for from of "
            "on a 100 basis at fy25 fy2025 2025 share own attributable equity shipment shipments shipped "
            "ship mine mined processed process production produce output volumes volume"
        ).split()
    )
    if set(q.split()) - allowed:
        return None
    if "quarter" in q.split() and "q4" not in q.split():
        return None
    if re.search(r"\b(production|produce|output)\b", q):
        return "Fortescue reports ore mined, ore processed and shipments separately. Which measure would you like to compare?"
    metrics = [
        k
        for k, p in [
            ("shipments", "shipments?|shipped|ship"),
            ("ore mined", "mined|mine"),
            ("ore processed", "processed|process"),
        ]
        if re.search(r"\b(" + p + r")\b", q)
    ]
    if not metrics:
        return None
    share = bool(re.search(r"\b(share|attributable|equity|own)\b", q))
    if share and "100" in q.split():
        return "Please specify either the 100% total or Fortescue’s share."
    if share and (len(names) > 1 or metrics != ["shipments"]):
        return "I can verify Fortescue’s share of shipments separately. Please ask for that measure alone."
    unit = "kt" if "kt" in q.split() else "Mt"
    when = "Q4" if "q4" in q.split() else "Annual"
    try:
        facts, warnings = load_facts(metadata=metadata)
    except (OSError, ValueError, sqlite3.Error):
        return "Rebuild the production snapshot with `python -m src.production_store`."
    if not any(r["company"] == FMG for r in facts):
        return "Fortescue’s June 2025 summary is unavailable in this snapshot. Check the report and rebuild."
    lines = [
        "| Company | Scope | Metric | Period end | Volume | Source |",
        "|---|---|---|---|---:|---|",
    ]
    for metric in metrics:
        rows = observations(facts, when + " " + metric, unit)
        for name in names:
            valid = [
                r
                for r in rows
                if r["product"] == "Iron ore"
                and r["company"] == name
                and r["basis"] == ("Fortescue share" if share else "100%")
            ]
            if len(valid) != 1:
                lines.append(
                    f"| {name} | — | {metric} | — | Unavailable in this snapshot | — |"
                )
                continue
            r = valid[0]
            lines.append(
                f"| {name} | {r['operation']} · {r['basis']} | {metric} | {when} · {r['ending']} | {fmt(r['value'])} {unit} | {r['source']} |"
            )
    lines.extend(
        [
            "",
            "Fortescue · June 2025 Quarterly Production Report. Volumes use wet metric tonnes.",
        ]
    )
    if "Rio Tinto" in names:
        lines.append(
            "Rio Tinto · Q4 2025 Operations Review. Pilbara and Fortescue group figures cover different scopes and dates."
        )
    return "\n".join(lines)
