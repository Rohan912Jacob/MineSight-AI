"""Reinterpret a Phase 11.2 scan using Phase 11.3 and review partial cells."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import pymupdf
from src.document_manager import DATA,report_path,list_reports
from src.production_store import BHP
from src.table_context import evidence,review
from src.table_semantics import interpret_table


def analyse(doc, content, generate, company=""):
    if hashlib.sha256(content).hexdigest()!=doc["digest"]:
        raise ValueError("PDF differs from saved discovery scan")
    result = dict(filename=doc["filename"],digest=doc["digest"],tables=[],headers=[],errors=[])
    with pymupdf.open(stream=content,filetype="pdf") as pdf:
        for n,raw in enumerate(doc["candidates"],1):
            table = interpret_table(raw)
            if raw["method"]=="ruled" and not table["proposals"] and not table["partial"]:
                sample = raw["rows"][:3]
                result["headers"].append(dict(page=raw["page"],table=n,sample=sample))
            if not table["partial"]:
                continue
            try:
                r = review(table,evidence(pdf,table["page"]),generate,company)
            except (ValueError,TypeError,KeyError) as exc:
                result["errors"].append(dict(table=n,error=str(exc)))
                r = review(table,[],None)
            result["tables"].append(dict(r,table=n))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan",type=Path)
    parser.add_argument("--full",action="store_true")
    args = parser.parse_args()
    root = DATA/"processed"/"evaluations"
    path = args.scan or max((root/"table_discovery_112").glob("*.jsonl"),default=None)
    if not path:
        parser.error("Run evaluation.discover_tables_112 first")
    generate = None
    if args.full:
        from src.llm import generate_response as generate
    folder = root/"table_context_114"
    folder.mkdir(parents=True,exist_ok=True)
    output = folder/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.jsonl")
    print("Scan",path.name,"|","Ollama" if generate else "offline")
    companies = {r["filename"]:r["company"] for r in list_reports()}
    failures = 0
    with path.open(encoding="utf-8-sig") as src,output.open("x",encoding="utf-8") as out:
        for line in src:
            d = json.loads(line)
            name = d["filename"]
            try:
                pdf = DATA/"raw"/BHP if name==BHP else report_path(dict(document_id=d["digest"]))
                if name!=pdf.name or d.get("error"):
                    raise ValueError("Invalid source registration or scan")
                r = analyse(d,pdf.read_bytes(),generate,companies.get(name,""))
            except Exception as exc:
                print(name,"ERROR",exc)
                failures += 1
                continue
            r.update(scan=path.name,full=args.full)
            print(json.dumps(r,ensure_ascii=False),file=out,flush=True)
            cells = [c for t in r["tables"] for c in t["cells"]]
            counts = Counter(c["suggestion"]["commodity"] for c in cells if "suggestion" in c)
            errors = len(r["errors"])+len(d.get("errors",[]))
            failures += errors
            print(d.get("title",name),"| partial",len(cells),"| suggestions",dict(counts),
                  "| remaining",len(cells)-sum(counts.values()),"| errors",errors)
            if not cells:
                for h in r["headers"][:2]:
                    print("Page",h["page"],"table",h["table"],str(h["sample"])[:330])
    print("Local review only",output)
    return int(failures>0)


if __name__=="__main__":
    raise SystemExit(main())
