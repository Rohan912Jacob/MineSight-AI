"""Single-command offline screening. All output remains unverified."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

import pymupdf
from evaluation.probe_pdf_118 import probe
from evaluation.screen_1118 import screen
from evaluation.recover_1122 import recover


def definitions(pages, codes):
    """Look for explicit long form (ABC) definitions. Keep alternatives separate."""
    found = defaultdict(list)
    for page, text in enumerate(pages, 1):
        for m in re.finditer(r"\(([A-Z]{2,7})\)", text):
            code = m[1]
            if code not in codes:
                continue
            words = re.findall(r"[A-Za-z]+",text[max(0,m.start()-100):m.start()])
            words = words[-len(code):]
            if "".join(w[0].upper() for w in words) != code:
                continue
            phrase = " ".join(words)
            if not re.search(r"(?<!\w)" + r"\s+".join(words) + r"\s*$", text[:m.start()]):
                continue
            found[code].append(dict(page=page,phrase=phrase))
    return dict(found)


def reconcile(doc, primary, extra):
    seen = set()
    expected = {}
    for t in doc["tables"]:
        for bucket in ("proposals","non_volume","partial"):
            for cell in t.get(bucket,[]):
                key = (t["page"],t["table"],cell["row"],cell["column"])
                if key in expected:
                    raise ValueError("Duplicate input coordinates")
                expected[key] = (bucket,cell["raw_value"])
    for recovered, items in ((False,primary),(True,extra)):
        for item in items:
            c = item["original"]
            where = item if recovered else c
            key = (where["page"],where["table"],c["row"],c["column"])
            if key in seen or key not in expected:
                raise ValueError("Duplicate or unknown result")
            bucket, value = expected[key]
            if (bucket=="partial") != recovered or c["raw_value"]!=value:
                raise ValueError("Result source mismatch")
            seen.add(key)
    if seen != expected.keys():
        raise ValueError("An input cell was lost")


def intake(path, model=None):
    doc = probe(path)
    content = path.read_bytes()
    primary = screen(doc,content,model)
    extra = recover(doc,content,model,extended=True)
    reconcile(doc,primary,extra)
    candidates = [x for x in extra if not x["issues"] and not x["aggregate"]]
    codes = sorted({x["candidate_label"] for x in candidates
                    if re.fullmatch("[A-Z]{2,7}",x["candidate_label"])})
    evidence = {}
    if codes:
        with pymupdf.open(stream=content,filetype="pdf") as pdf:
            evidence = definitions((p.get_text() for p in pdf),codes)
    totals = sum(x["aggregate"] for x in extra)
    counts = dict(screened_inputs=len(primary),
                  primary_aligned=sum(bool(x["alignment"]) for x in primary),
                  primary_flagged=sum(bool(x["issues"]) for x in primary),
                  partial=len(extra),aligned_candidates=len(candidates),
                  totals_excluded=totals,other_unresolved=len(extra)-totals-len(candidates))
    hints = dict(Counter(x["hint"] or "unclassified" for x in candidates))
    return dict(status="unverified",filename=path.name,pdf_digest=doc["digest"],model=model,
                scan=doc["summary"],errors=doc["errors"],skips=doc["skips"],
                counts=counts,hints=hints,codes=codes,definition_candidates=evidence,
                primary=primary,recovery=extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf",type=Path,nargs="+",required=True)
    parser.add_argument("--ollama",action="store_true")
    parser.add_argument("--model",default="qwen3:4b-instruct-2507-q4_K_M")
    args = parser.parse_args()
    folder = Path("data/processed/evaluations/intake_1124")
    folder.mkdir(parents=True,exist_ok=True)
    failed = False
    for path in args.pdf:
        try:
            report = intake(path,args.model if args.ollama else None)
            dest = folder/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ.json")
            with dest.open("x",encoding="utf-8") as f:
                json.dump(report,f,ensure_ascii=False,indent=2)
            print(path.name,report["scan"])
            print(report["counts"],"| candidate hints",report["hints"])
            for code in report["codes"]:
                hits = report["definition_candidates"].get(code,[])
                print(code,"| possible definitions",hits[:3] or "none")
            if not report["primary"] and not report["recovery"]:
                print("No input cells found. Coverage unknown.")
            if report["errors"]:
                print("Incomplete scan",report["errors"])
                failed = True
            print("Unverified local report",dest)
        except Exception as exc:
            print(path.name,type(exc).__name__,str(exc),file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
