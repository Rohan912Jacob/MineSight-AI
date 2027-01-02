"""Read a saved scan. No PDF scan, model call, or database update."""
from collections import Counter
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
from src.table_semantics import interpret_table


def run(source, folder):
    folder.mkdir(parents=True,exist_ok=True)
    output = folder / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.jsonl")
    print("Input",source.name)
    errors = 0
    with source.open(encoding="utf-8-sig") as src, output.open("x",encoding="utf-8") as out:
        for line in src:
            doc = json.loads(line)
            tables = []
            skips = Counter()
            for number,table in enumerate(doc.get("candidates",[]),1):
                result = interpret_table(table)
                result["table"] = number
                skips.update(result["skipped"])
                tables.append(result)
            proposals = [p for t in tables for p in t["proposals"]]
            problems = len(doc.get("errors",[]))+int("error" in doc)
            errors += problems
            print(doc.get("title"),"| tables with proposals",sum(bool(t["proposals"]) for t in tables),
                  "/",len(tables),"| cells",len(proposals),"| partial",sum(len(t["partial"]) for t in tables),"| commodities",
                  len({p["commodity"] for p in proposals}),"| scan errors",problems)
            merged = [t for t in tables if t.get("merged_columns")]
            if merged:
                print("  Merged tables",len(merged),"| comparisons kept separately",
                      sum(len(t["comparisons"]) for t in merged))
                sample = next((t for t in merged if t["proposals"]),None)
                if sample:
                    first = sample["proposals"][0]["row"]
                    print("  Sample",sample["proposals"][0]["label"],[
                        (p["period"],"guidance" if p["guidance"] else "actual",p["raw_value"])
                        for p in sample["proposals"] if p["row"]==first])
            print("  Review",dict(skips.most_common(3)))
            print(json.dumps(dict(scan=source.name, filename=doc.get("filename"),digest=doc.get("digest"),
                                  scan_errors=problems,tables=tables),ensure_ascii=False),file=out)
    print("Local unverified review file",output)
    return int(errors>0)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan",type=Path)
    args = parser.parse_args()
    base = Path("data/processed/evaluations")
    source = args.scan or max((base/"table_discovery_112").glob("*.jsonl"),default=None)
    if not source:
        parser.error("Run python -m evaluation.discover_tables_112 first.")
    raise SystemExit(run(source,base/"table_semantics_113"))
