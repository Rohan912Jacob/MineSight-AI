"""Read-only screening of an existing probe. Never change or re-extract its rows."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re

MASS = {"t","kt","mt","m wmt","wmt","oz","kg"}
PRICE = re.compile(r"\$|\b(?:usd|aud|eur|price[s]?|costs?|revenue)\b",re.I)
RATE = re.compile(r"/\s*(?:t|tonnes?|kt|kg|oz|lb)\b|\b(?:grade|per tonne)\b",re.I)
QUALIFIERS = ("equivalent","hydrate","sales","shipments","production","payable")


def audit(report):
    for t in report["tables"]:
        rows = t["raw_rows"]
        for c in t["proposals"]:
            i,j = c["row"],c["column"]
            if not (1<=i<=len(rows) and 1<=j<=len(rows[i-1])) or rows[i-1][j-1]!=c["raw_value"]:
                raise ValueError("Proposal does not match its source cell")
            label = c["label"]
            text = label+" "+c["header"]
            issues = []
            if c["unit"].casefold() in MASS:
                if PRICE.search(text):
                    issues.append("price_or_cost")
                elif RATE.search(text):
                    issues.append("grade_or_rate")
            if re.search(r"\bequivalent\b|\b(?:CuEq|ZnEq)\b",label,re.I):
                issues.append("equivalent")
            if re.search(r"\bhydrate\b",label,re.I):
                issues.append("hydrate")
            if re.search(r"\b(?:sales|shipments?)\b",label,re.I):
                issues.append("sales_or_shipments")
            section = None
            for row in reversed(rows[len(t.get("headers",[])):i-1]):
                if row and row[0] and not any(row[1:]):
                    section = row[0]
                    break
            yield dict(page=t["page"],table=t["table"],proposal=c,
                       preceding_heading_candidate=section,
                       qualifiers=[q for q in QUALIFIERS if q in label.casefold()],
                       flags=issues,status="manual_review")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("probe",type=Path)
    args = parser.parse_args()
    raw = args.probe.read_bytes()
    report = json.loads(raw)
    cells = list(audit(report))
    if len(cells)!=report["summary"]["proposals"]:
        raise ValueError("Proposal count mismatch")
    flags = Counter(flag for c in cells for flag in c["flags"])
    counts = Counter(c["page"] for c in cells if c["flags"])
    print(report["filename"],"| screened",len(cells),"| flagged",sum(counts.values()))
    print("Flags (can overlap)",dict(flags))
    print("Flagged by page",dict(counts))
    print("Unflagged cells still need manual verification.")
    out = Path("data/processed/evaluations/audit_probe_1110")
    out.mkdir(parents=True,exist_ok=True)
    path = out/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.json")
    with path.open("x",encoding="utf-8") as f:
        json.dump(dict(probe=args.probe.name,probe_digest=hashlib.sha256(raw).hexdigest(),
                       pdf_digest=report["digest"],cells=cells),f,ensure_ascii=False,indent=2)
    print(path)


if __name__=="__main__":
    main()
