"""Classify exactly the original proposals. No PDF re-scan or source edits."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from src.metric_semantics import classify, VOLUME


def review(doc):
    rows = []
    for t in doc["tables"]:
        title = " ".join(r[0] for r in t.get("headers",[]) if r)
        for c in t["proposals"]:
            i,j = c["row"],c["column"]
            grid = t["raw_rows"]
            if not (1<=i<=len(grid) and 1<=j<=len(grid[i-1])) or grid[i-1][j-1]!=c["raw_value"]:
                raise ValueError("Source cell mismatch")
            item = classify(c,title)
            kind = item["metric"]
            group = "volume" if kind in VOLUME else "review" if kind=="unknown" else "non_volume"
            rows.append(dict(page=t["page"],table=t["table"],original_unit=c["unit"],
                             category=group,**item))
    if len(rows)!=doc["summary"]["proposals"]:
        raise ValueError("Proposal count mismatch")
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("probe",type=Path)
    args = parser.parse_args()
    raw = args.probe.read_bytes()
    doc = json.loads(raw)
    rows = review(doc)
    folder = Path("data/processed/evaluations/metrics_1111")
    folder.mkdir(parents=True,exist_ok=True)
    dest = folder/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.json")
    with dest.open("x",encoding="utf-8") as out:
        json.dump(dict(input_digest=hashlib.sha256(raw).hexdigest(),pdf_digest=doc["digest"],
                       status="unverified",rows=rows),out,ensure_ascii=False,indent=2)
    print("Original proposals",len(rows),dict(Counter(r["category"] for r in rows)))
    print("Metrics",dict(Counter(r["metric"] for r in rows)))
    print("Qualifiers",dict(Counter(q for r in rows for q in r["qualifiers"])))
    print("Non-volume units",dict(Counter(r["unit"] for r in rows if r["category"]=="non_volume")))
    print("Unverified review only",dest)


if __name__=="__main__":
    main()
