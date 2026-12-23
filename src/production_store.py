"""Build a local SQLite snapshot from supported 2025 report layouts."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from src.document_manager import DATA, report_path

DB = DATA / "processed" / "minesight_production_v1.sqlite3"
BHP = "bhp_2025.pdf"
RIO = "Rio Tinto"
NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
SCHEMA = """
CREATE TABLE facts(
 company TEXT NOT NULL, filename TEXT NOT NULL, page INTEGER NOT NULL,
 product TEXT NOT NULL, operation TEXT NOT NULL, basis TEXT NOT NULL,
 metric TEXT NOT NULL, period TEXT NOT NULL, unit TEXT NOT NULL,
 amount TEXT NOT NULL, upper_bound TEXT, evidence TEXT NOT NULL,
 UNIQUE(filename, product, operation, basis, metric, period),
 CHECK(page>0 AND unit IN ('kt','Mt','%')));
CREATE TABLE snapshot(digest TEXT NOT NULL);
"""


def signature(rows):
    columns = (
        "filename",
        "content_type",
        "page_number",
        "table_number",
        "commodity",
        "text",
    )
    values = [[r.get(k) for k in columns] for r in rows]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def number(value):
    return value.replace(",", "")


def bhp_facts(rows):
    for r in rows:
        if (
            r.get("filename") != BHP
            or r.get("content_type") != "table"
            or r.get("page_number") != 1
            or r.get("table_number") != 1
        ):
            continue
        text = " ".join(r["text"].split())
        match = re.search(r"Production: (.*?) \((kt|Mt)\)", text)
        if not match or not r.get("commodity"):
            raise ValueError("Unrecognised BHP production row: " + text[:100])
        name, unit = match.groups()
        product = r["commodity"]
        basis = "100%" if "(100% basis)" in name else "reported"
        op = name.replace(" (100% basis)", "").split(" – ")[-1]
        if op == product:
            op = "Group"
        prefix = ("BHP", BHP, 1, product, op, basis)
        fields = dict(
            re.findall(
                r"(Quarter performance - Q4 FY25|Full year performance - "
                r"(?:FY25|v FY24)|Guidance - FY2[56]e): (.*?)(?=\.(?: |$)|$)",
                text,
            )
        )
        for label, period in [
            ("Quarter performance - Q4 FY25", "Q4 FY25"),
            ("Full year performance - FY25", "FY25"),
        ]:
            raw = fields.get(label, "")
            if not re.fullmatch(NUM, raw):
                raise ValueError(f"Unrecognised {op} {period} amount: {raw!r}")
            yield (*prefix, "production", period, unit, number(raw), None, text)
        yoy = fields.get("Full year performance - v FY24", "")
        if re.fullmatch(r"\(\d+(?:\.\d+)?%\)|[+-]?\d+(?:\.\d+)?%", yoy):
            yield (
                *prefix,
                "growth",
                "FY25",
                "%",
                yoy.replace("(", "-").rstrip("%)"),
                None,
                text,
            )
        for period in ["FY25", "FY26"]:
            raw = fields.get("Guidance - " + period + "e", "")
            m = re.fullmatch(rf"({NUM})\s*[-–—]\s*({NUM})(?:[ivx]+)?", raw)
            if m:
                yield (
                    *prefix,
                    "guidance",
                    period,
                    unit,
                    number(m[1]),
                    number(m[2]),
                    text,
                )

    # Preserve the reporting basis from the narrative, where it is explicit.
    found = set()
    for r in rows:
        if (
            r.get("filename") == BHP
            and r.get("page_number") == 4
            and r.get("content_type") == "text"
        ):
            text = " ".join(r["text"].split())
            for m in re.finditer(
                rf"\b(WAIO|Samarco) {NUM} Mt .{{0,24}}?\|\s*({NUM}) Mt \(100% basis\)",
                text,
            ):
                if m[1] == "WAIO":  # already present in the summary
                    continue
                if m.group() not in found:
                    found.add(m.group())
                    yield (
                        "BHP",
                        BHP,
                        4,
                        "Iron ore",
                        m[1],
                        "100%",
                        "production",
                        "FY25",
                        "Mt",
                        number(m[2]),
                        None,
                        m.group(),
                    )


def rio_facts(path, filename):
    with pymupdf.open(path) as pdf:
        if len(pdf) < 11 or "fourth quarter 2025 production results" not in " ".join(
            pdf[0].get_text().split()
        ):
            raise ValueError("Unsupported Rio Tinto PDF layout")
        pages = {i: " ".join(pdf[i - 1].get_text().split()) for i in (2, 8, 11)}
    for page, items in [
        (
            8,
            [
                ("Bauxite", "Bauxite"),
                ("Bauxite third party shipments", "Bauxite"),
                ("Alumina1", "Alumina"),
                ("Aluminium", "Primary aluminium"),
                ("Recycled aluminium", "Recycled aluminium"),
            ],
        ),
        (
            11,
            [
                ("Borates - B2O3 content", "Borates (B2O3 content)"),
                ("Titanium dioxide slag - TiO2", "Titanium dioxide slag"),
            ],
        ),
    ]:
        text = pages[page].replace("‘", "'").replace("’", "'")
        header = "Rio Tinto share of production ('000 tonnes) Q4 2025 vs Q4 2024 vs Q3 2025 2025 vs 2024"
        if header not in text:
            raise ValueError(f"Missing Rio column header on page {page}")
        body = text.split(header, 1)[1].split("Rio Tinto share of production")[0]
        for label, product in items:
            qty = "third-party shipments" if "shipments" in label else "production"
            pattern = (
                r"(?:^|(?<=%))\s*"
                + re.escape(label)
                + rf" ({NUM}) [+-]?\d+ % [+-]?\d+ % ({NUM}) ([+-]?\d+) %"
            )
            matches = list(re.finditer(pattern, body))
            if len(matches) != 1:
                raise ValueError(f"Ambiguous or missing Rio row: {label}")
            m = matches[0]
            prefix = (RIO, filename, page, product, "Group", "Rio share")
            detail = header + " " + m.group().strip()
            for period, value in [("Q4 2025", m[1]), ("2025", m[2])]:
                yield (*prefix, qty, period, "kt", number(value), None, detail)
            if qty == "production":
                yield (*prefix, "growth", "2025", "%", m[3], None, detail)
    text = pages[2]
    if "Units 2026 guidance" not in text:
        raise ValueError("Missing Rio guidance header")
    for label, product, basis in [
        ("Copper production (consolidated)6", "Copper", "consolidated"),
        ("Lithium, LCE production", "Lithium carbonate equivalent", "Rio share"),
        ("Bauxite production", "Bauxite", "Rio share"),
        ("Alumina production7", "Alumina", "Rio share including 100% QAL"),
        ("Aluminium production8", "Primary aluminium", "Rio share"),
    ]:
        matches = list(
            re.finditer(re.escape(label) + rf" (kt|Mt) ({NUM}) - ({NUM})(?= |$)", text)
        )
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous guidance: " + label)
        m = matches[0]
        yield (
            RIO,
            filename,
            2,
            product,
            "Group",
            basis,
            "guidance",
            "2026",
            m[1],
            number(m[2]),
            number(m[3]),
            "2026 guidance " + m.group(),
        )


def publish(path, facts, digest):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        stage = Path(temp) / "snapshot.db"
        with closing(sqlite3.connect(stage)) as db, db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO facts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", facts)
            db.execute("INSERT INTO snapshot VALUES (?)", (digest,))
            totals = db.execute(
                "SELECT company, count(*) FROM facts GROUP BY company"
            ).fetchall()
            if not totals or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Invalid snapshot")
        stage.replace(path)
    return totals


def build(rows, docs, path=DB):
    rio = [
        d
        for d in docs.values()
        if d["company"] == RIO and str(d["financial_year"]) == "2025"
    ]
    if len(rio) != 1 or BHP not in docs:
        raise ValueError("Expected BHP FY25 and one Rio Tinto 2025 report.")
    pdf = report_path(rio[0])
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != rio[0]["document_id"]:
        raise ValueError("Uploaded PDF differs from the registered file")
    facts = list(bhp_facts(rows))
    if sum(r[6:8] == ("production", "Q4 FY25") for r in facts) != 14:
        raise ValueError(
            "Expected the 14 BHP summary rows. Existing database unchanged."
        )
    if not any(r[4:8] == ("Samarco", "100%", "production", "FY25") for r in facts):
        print("Warning: no separate Samarco 100% row found on page 4.")
    facts.extend(rio_facts(pdf, rio[0]["filename"]))
    from src.fortescue import FMG, read_report
    targets=[d for d in docs.values() if d["company"]==FMG and str(d["financial_year"])=="2025"]
    if len(targets)>1:
        raise ValueError("Multiple Fortescue 2025 reports. Select a unique quarterly review before rebuilding.")
    if targets:
        facts.extend(read_report(targets[0]))
    return publish(path, facts, signature(rows))


if __name__ == "__main__":
    from src.company_search import catalogue
    from src.index_manager import load_combined_index

    _, rows = load_combined_index()
    print("Facts by company", dict(build(rows, catalogue(rows))))
    print("SQLite snapshot", DB)
