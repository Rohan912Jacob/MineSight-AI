"""Probe one unregistered PDF or run the synthetic example. No catalogue queries."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from evaluation.discover_tables_112 import scan
from src.table_semantics import interpret_table
from src.operation_context import attach


def demo(path):
    """Render a real PDF so the demo exercises discovery as well as parsing."""
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((50,55), "Fictional production report - synthetic test only")
        for x in (50,225,350,500):
            page.draw_line((x,90),(x,210))
        for y in range(90,211,30):
            page.draw_line((50,y),(500,y))
        grid = [("Production", "FY32", "FY33 guidance"),
                ("Zinc (kt)", "18.5", "19 - 22"),
                ("Silver (oz)", "12,400", "12,800 - 13,200"),
                ("Unspecified (kt)", "11", "10 - 13")]
        for n,row in enumerate(grid):
            for x,text in zip((57,232,357),row):
                page.insert_text((x,110+n*30),text,fontsize=10)
        pdf.save(path)


def probe(path):
    raw = scan(path)
    tables = []
    skips = Counter()
    for number,candidate in enumerate(raw.pop("candidates"),1):
        table = interpret_table(candidate)
        attach(table,candidate["rows"])
        skips.update(table["skipped"])
        tables.append(dict(table,table=number,raw_rows=candidate["rows"]))
    cells = [p for t in tables for p in t["proposals"]]
    summary = dict(pages=raw["pages"],tables=len(tables),proposals=len(cells),
                   partial=sum(len(t["partial"]) for t in tables),
                   comparisons=sum(len(t.get("comparisons",[])) for t in tables),
                   no_text=len(raw["no_words"]),errors=len(raw["errors"]))
    summary["non_volume"] = sum(len(t["non_volume"]) for t in tables)
    summary["metrics"] = dict(Counter(c["metric"] for c in cells))
    return dict(raw,filename=path.name,status="unverified",summary=summary,
                skips=dict(skips),tables=tables)


def demo_ok(result):
    values = [(p["commodity"],p["period"],p["guidance"],p["unit"],p["raw_value"])
              for t in result["tables"] for p in t["proposals"]]
    return (not result["errors"] and result["summary"]["partial"]==2 and values==[
        ("zinc","FY32",False,"kt","18.5"),("zinc","FY33",True,"kt","19 - 22"),
        ("silver","FY32",False,"oz","12,400"),("silver","FY33",True,"oz","12,800 - 13,200")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pdf",type=Path)
    mode.add_argument("--demo",action="store_true")
    args = parser.parse_args()
    if args.demo:
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"synthetic.pdf"
            demo(path)
            result = probe(path)
    else:
        if not args.pdf.is_file() or args.pdf.suffix.lower()!=".pdf":
            parser.error("Supply an existing local PDF file")
        result = probe(args.pdf)
    result["synthetic"] = args.demo
    folder = Path("data/processed/evaluations/pdf_probe_118")
    folder.mkdir(parents=True,exist_ok=True)
    out = folder/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.json")
    with out.open("x",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(result["filename"],result["summary"])
    print("Review reasons",result["skips"])
    print("Unverified local output",out)
    if args.demo:
        ok = demo_ok(result)
        print("Synthetic PDF check","PASS" if ok else "REVIEW")
        return int(not ok)
    if result["summary"]["no_text"]==result["pages"]:
        print("No searchable text. OCR may be needed.")
    elif not result["summary"]["proposals"]:
        print("No supported labelled cells. Inspect the page layout manually.")
    return int(bool(result["errors"]))


if __name__=="__main__":
    raise SystemExit(main())
