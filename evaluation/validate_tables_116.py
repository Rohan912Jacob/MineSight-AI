"""Compare saved proposals with a signature-checked catalogue. No ingestion."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from src.data_catalogue import load_catalogue
from src.document_manager import DATA,report_path
from src.production_store import BHP
from src.table_validation import compare


def check(doc, registry, catalogue, root=DATA):
    name = doc["filename"]
    entry = registry[name]
    path = root/"raw"/BHP if name==BHP else report_path(entry,root)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream,"sha256").hexdigest()
    if (path.name!=name or digest!=doc["digest"] or
            (name!=BHP and digest!=entry["document_id"])):
        raise ValueError("Source changed since scan")
    results = []
    for table in doc["tables"]:
        title = " ".join(row[0] for row in table.get("headers",[]) if row)
        for p in table["proposals"]:
            context = dict(p,header=title+" "+p["header"])
            result = compare(context,table["page"],name,entry["company"],catalogue)
            results.append(dict(table=table["table"],page=table["page"],proposal=p,**result))
    return dict(filename=name,digest=digest,scan=doc["scan"],company=entry["company"],
                partial=sum(len(t["partial"]) for t in doc["tables"]),
                comparisons=sum(len(t.get("comparisons",[])) for t in doc["tables"]),
                scan_errors=doc.get("scan_errors",0),results=results)


def main():
    from src.company_search import catalogue as registry
    from src.index_manager import load_combined_index
    parser = argparse.ArgumentParser()
    parser.add_argument("--input",type=Path)
    args = parser.parse_args()
    root = DATA/"processed"/"evaluations"
    source = args.input or max((root/"table_semantics_113").glob("*.jsonl"),default=None)
    if not source:
        parser.error("Run python -m evaluation.interpret_tables_113 first")
    _,metadata = load_combined_index()
    docs = registry(metadata)
    cat = load_catalogue(metadata=metadata,reports=docs)
    print("Input",source.name,"| catalogue observations",len(cat.observations))
    for warning in cat.warnings:
        print("Warning",warning)
    folder = root/"table_validation_116"
    folder.mkdir(parents=True,exist_ok=True)
    dest = folder/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.jsonl")
    total = Counter()
    seen = set()
    errors = 0
    with source.open(encoding="utf-8-sig") as src,dest.open("x",encoding="utf-8") as out:
        for line in src:
            doc = json.loads(line)
            try:
                if doc["filename"] in seen:
                    raise ValueError("Duplicate report")
                record = check(doc,docs,cat)
                seen.add(record["filename"])
            except (ValueError,KeyError,OSError) as exc:
                print("Skipped",doc.get("filename"),str(exc))
                errors += 1
                continue
            errors += record["scan_errors"]
            counts = Counter(r["status"] for r in record["results"])
            total.update(counts)
            print(record["company"],dict(counts),"| partial",record["partial"],
                  "| comparisons excluded",record["comparisons"])
            print(json.dumps(record,ensure_ascii=False),file=out)
    missing = set(docs)-seen
    print("Total",sum(total.values()),dict(total),"| reports absent",len(missing),"| errors",errors)
    print("Agreement checks numerical consistency only. No facts published.")
    print(dest)
    return int(bool(errors or missing))


if __name__=="__main__":
    raise SystemExit(main())
