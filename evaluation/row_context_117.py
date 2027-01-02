"""Review additional links from an existing discovery scan. No database writes."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from src.data_catalogue import load_catalogue
from src.document_manager import DATA,report_path
from src.production_store import BHP
from src.row_context import review
from src.table_semantics import interpret_table


def analyse(doc,cat,company):
    rows = []
    partial = 0
    for n,table in enumerate(doc["candidates"],1):
        partial += len(interpret_table(table)["partial"])
        for item in review(table,cat,doc["filename"],company):
            rows.append(dict(item,table=n))
    counts = Counter(r["source"] if r["status"]=="linked" else "review" for r in rows)
    print(company,"| partial linked",counts["partial"],"/",partial,
          "| extra cells",counts["recovered"],"| review",counts["review"],
          "| remaining partial",partial-counts["partial"])
    return rows


def main():
    from src.index_manager import load_combined_index
    from src.company_search import catalogue
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan",type=Path)
    args = parser.parse_args()
    root = DATA/"processed"/"evaluations"
    path = args.scan or max((root/"table_discovery_112").glob("*.jsonl"),default=None)
    if not path:
        parser.error("Run evaluation.discover_tables_112 first")
    _,metadata = load_combined_index()
    docs = catalogue(metadata)
    cat = load_catalogue(metadata=metadata,reports=docs)
    for warning in cat.warnings:
        print("Warning",warning)
    folder = root/"row_context_117"
    folder.mkdir(parents=True,exist_ok=True)
    dest = folder/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.jsonl")
    seen = set()
    print("Discovery scan",path.name)
    with path.open(encoding="utf-8-sig") as src, dest.open("x",encoding="utf-8") as out:
        for line in src:
            doc = json.loads(line)
            name = doc["filename"]
            if name in seen or doc.get("error") or doc.get("errors"):
                raise ValueError("Duplicate or incomplete report scan")
            seen.add(name)
            entry = docs[name]
            pdf = DATA/"raw"/BHP if name==BHP else report_path(entry)
            with pdf.open("rb") as stream:
                digest = hashlib.file_digest(stream,"sha256").hexdigest()
            if pdf.name!=name or digest!=doc["digest"] or (name!=BHP and digest!=entry["document_id"]):
                raise ValueError("Report changed since discovery")
            result = analyse(doc,cat,entry["company"])
            print(json.dumps(dict(filename=name,scan=path.name,digest=digest,rows=result),
                             ensure_ascii=False),file=out)
    print("Catalogue-assisted review only. No new facts published.",dest)
    return int(seen!=set(docs))


if __name__=="__main__":
    raise SystemExit(main())
