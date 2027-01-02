"""Review report-local name evidence on the original probe, preserving prior results."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from evaluation.review_sections_1112 import enrich
from src.operation_links import annotate
from src.table_captions import add_captions
import pymupdf


def replay(doc, content):
    if hashlib.sha256(content).hexdigest()!=doc["digest"]:
        raise ValueError("PDF differs from the original probe")
    rows = annotate(doc["tables"],enrich(doc))
    with pymupdf.open(stream=content,filetype="pdf") as pdf:
        diagnostics = add_captions(pdf,doc["tables"],rows)
    return rows,diagnostics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("probe",type=Path)
    parser.add_argument("--pdf",required=True,type=Path)
    args = parser.parse_args()
    path = args.probe
    raw = path.read_bytes()
    doc = json.loads(raw)
    rows,diagnostics = replay(doc,args.pdf.read_bytes())
    for diagnostic in diagnostics[:4]:
        print("Caption candidate",diagnostic)
    explicit = [c for c in rows if c["section_context"]]
    linked = [c for c in rows if c["operation_link"]]
    remaining = [c for c in rows if not c["section_context"] and not c["operation_link"]]
    print("Proposals",len(rows),"| explicit",len(explicit),"| name only",len(linked),
          "| unresolved",len(remaining))
    print("Name methods",dict(Counter(c["operation_link"]["method"] for c in linked)))
    print("Name only by page",dict(Counter(c["page"] for c in linked)))
    print("Unresolved by page",dict(Counter(c["page"] for c in remaining)))
    samples = {}
    grids = {(t["page"],t["table"]):t["raw_rows"] for t in doc["tables"]}
    for c in remaining:
        key = c["page"],c["table"]
        if key not in samples:
            i = c["row"]
            samples[key] = [r[0][:90] for r in grids[key][max(0,i-3):i] if r and r[0]]
    for key,labels in list(samples.items())[:5]:
        print("Page",key[0],"table",key[1],labels)
    folder = Path("data/processed/evaluations/captions_1114")
    folder.mkdir(parents=True,exist_ok=True)
    dest = folder/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.json")
    with dest.open("x",encoding="utf-8") as f:
        json.dump(dict(status="unverified",probe_digest=hashlib.sha256(raw).hexdigest(),
                       pdf_digest=doc["digest"],rows=rows),f,ensure_ascii=False,indent=2)
    print("Review only. No ownership inferred.",dest)


if __name__=="__main__":
    main()
