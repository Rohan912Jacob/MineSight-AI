"""Replay original probe rows, preserving qualifications and source references."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from evaluation.review_metrics_1111 import review
from src.operation_context import scopes,clean


def enrich(doc):
    tables = {}
    for t in doc["tables"]:
        key = (t["page"],t["table"])
        if key in tables:
            raise ValueError("Duplicate source table")
        tables[key] = (t["raw_rows"],scopes(t["raw_rows"]))
    rows = review(doc)
    for c in rows:
        grid,mapping = tables[c["page"],c["table"]]
        if clean(grid[c["row"]-1][0])!=clean(c["label"]):
            raise ValueError("Source label mismatch")
        c["section_context"] = mapping.get(c["row"])
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("probe",type=Path)
    args = parser.parse_args()
    raw = args.probe.read_bytes()
    doc = json.loads(raw)
    rows = enrich(doc)
    attached = [c for c in rows if c["section_context"]]
    counts = Counter((c["section_context"]["operation_candidate"],
                      c["section_context"]["share_percent"]) for c in attached)
    print("Section candidates",len(attached),"/",len(rows),"| unresolved",len(rows)-len(attached))
    print("Candidates by category",dict(Counter(c["category"] for c in attached)))
    for (name,pct),count in counts.most_common(12):
        print(name,pct+"%",count)
    print("Unresolved by page",dict(Counter(c["page"] for c in rows if not c["section_context"])))
    samples = []
    for t in doc["tables"]:
        for line in t["raw_rows"]:
            text = clean(" ".join(x or "" for x in line))
            if "%" in text and "share" in text.lower() and not any(
                    c["section_context"]["heading"] in text for c in attached):
                samples.append((t["page"],text[:100]))
    print("Unmatched heading examples",samples[:3])
    folder = Path("data/processed/evaluations/sections_1112")
    folder.mkdir(parents=True,exist_ok=True)
    dest = folder/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(dict(status="unverified",probe_digest=hashlib.sha256(raw).hexdigest(),
                       pdf_digest=doc["digest"],rows=rows),f,ensure_ascii=False,indent=2)
    print("Unverified headings only. Volumes unchanged.",dest)


if __name__=="__main__":
    main()
