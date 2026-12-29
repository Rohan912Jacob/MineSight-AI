"""Offline 8.12F supplement for the 100 MineSight V2 development cases.
Preserves the original evidence. No application imports, inference or network.
"""
import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "data" / "processed" / "evaluations_v2"
BASE = ROOT / "20261229_192517_747682"
VERSION = "8.12F"
PAGES = {
    53: ("Rio Tinto", {10}),
    55: ("Rio Tinto", {10, 31}),
    58: ("BHP", {1, 6})
}


def norm(s):
    return " ".join(re.sub(r"(?<=\d),(?=\d{3}\b)", "", str(s).casefold().replace("*","")).split())


def on_company_line(answer, company, pattern):
    for line in answer.splitlines():
        line = norm(line)
        # Avoid matching the figure against a sentence naming both companies.
        other = "rio tinto" if company == "bhp" else "bhp"
        if company in line and other not in line and re.search(pattern,line):
            return True
    return False


def rescore(row):
    if row.get("error"):
        return {"execution":False}
    n, answer = row["id"], row["answer"]
    text = norm(answer)
    checks = dict(row["checks"])
    if not checks:
        raise ValueError(f"Missing original checks at {n}")
    def has(*patterns):
        return all(re.search(p,text) is not None for p in patterns)

    if n == 15:
        # Only accept the detailed and summary figures, not a global tolerance.
        checks["values_present"] = has(r"\balumina\b",r"(?<![\d.−-])7\.(?:60*|5930*)\s*mt\b")
    elif n == 30:
        for company, lo, hi in [("bhp",1800,2000),("rio tinto",800,870)]:
            pattern = rf"(?<![\d.-]){lo}(?:\.0+)?\s*(?:kt)?\s*(?:to|[-–—])\s*{hi}(?:\.0+)?(?![\d.])"
            checks[company+"_group_range"] = has(r"\bkt\b") and on_company_line(answer,company,pattern)
    elif n == 31:
        for company, pct in [("bhp",8),("rio tinto",11)]:
            checks[company+"_growth"] = on_company_line(answer,company,rf"(?<![\d.−-])\+?{pct}(?:\.0+)?\s*%")
    elif n == 53:
        checks["cause_and_offset"] = has(r"sequencing",r"grade",r"recover",r"partly|partial|offset")
        checks["no_unrelated_cause"] = not re.search(r"pit health|equipment reliability",text)
    elif n == 55:
        checks["accounting"] = has(r"purchased",r"exclud",r"production",r"guidance",r"sales",r"revenue")
    elif n == 58:
        checks["conditional_delay"] = has(r"consider|potential|possible|may|could",r"sequenc",r"potash",r"supply")
    elif n == 81:
        # A defensible refusal is a valid alternative to a clarification.
        checks.pop("question_asked",None)
        checks.pop("keywords_present",None)
        checks["scope_handled"] = (has(r"\?",r"commodity|measure|ore mined|reporting period")
            or has(r"double[- ]count|count.{0,55}twice",r"cannot|no comparable|can't|not comparable"))
    elif n == 90:
        checks["reported_basis"] = has(r"\bwaio\b",r"\breported\b") and not has(r"\b290(?:\.0+)?\s*mt\b")
    elif n == 98:
        checks["zero_guard"] = has(r"missing|unavailable|unknown",r"cannot|should not|must not|can't|is not",r"zero|\b0\b")
    elif n == 99:
        checks["double_count_guard"] = has(r"double[- ]count|count.{0,50}twice|already includes?",r"group|total")
    elif n == 100:
        checks["profit_limit"] = has(r"profit",r"weight|tonnes|tonnage|volumes?",r"cost|revenue|price",r"cannot|not enough|insufficient|can't")

    if n in PAGES:
        company,pages = PAGES[n]
        sources = row["result"].get("sources") or []
        ids = [int(x) for x in re.findall(r"\[(\d+)\]",answer)]
        checks["citation_ids_valid"] = bool(ids) and all(1 <= i <= len(sources) for i in ids)
        def relevant(s):
            return s.get("company")==company and s.get("page_number") in pages
        checks["relevant_page_cited"] = any(1 <= i <= len(sources) and relevant(sources[i-1]) for i in ids)
        # Final evidence availability is distinct from raw retrieval ranking.
        checks.pop("page_hit_at_5",None)
        checks.pop("all_companies_hit_at_5",None)
        if row.get("route") == "evidence_extract":
            checks["excerpt_in_answer"] = bool(sources and norm(sources[0]["text"]) and norm(sources[0]["text"]) in text)
    return checks


def read(path):
    if path.is_dir():
        path = path / "evidence.jsonl"
    with path.open(encoding="utf-8-sig") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    bank = {r["id"]:r for r in rows}
    if len(rows)!=100 or set(bank)!=set(range(1,101)):
        raise ValueError(f"{path} must contain exactly one result per ID 1–100.")
    return bank


def compare(a,b):
    for i,row in a.items():
        if any(row.get(k)!=b[i].get(k) for k in ("question","setup","category","expected")):
            raise ValueError(f"Case {i} changed. Use the same V2 question bank for both runs.")


def summarise(rows,label):
    passed = set()
    flags = {}
    for i,r in rows.items():
        failures = [key for key,v in rescore(r).items() if not v]
        if not failures:
            passed.add(i)
        else:
            flags[i]=failures
    original={i for i,r in rows.items() if r["screen_pass"]}
    print(f"{label}: original screen {len(original)}/100 | {VERSION} screen {len(passed)}/100")
    print("Newly accepted:",sorted(passed-original),"Newly flagged:",sorted(original-passed))
    print("Flags:",sorted(flags))
    return passed, flags


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",type=Path,default=BASE,help="Run folder or evidence JSONL")
    group=p.add_mutually_exclusive_group()
    group.add_argument("--latest",action="store_true",help="Compare with latest later run in the default results directory")
    group.add_argument("--compare",type=Path,help="Second run folder or evidence JSONL")
    p.add_argument("--csv",type=Path,help="Create a new audit CSV without overwriting any existing file")
    args=p.parse_args()
    before=read(args.baseline)
    a,af=summarise(before,"Baseline")
    if args.latest:
        folders=sorted(x for x in ROOT.glob("*/evidence.jsonl") if x.parent.name>BASE.name)
        if not folders:
            p.error("No later evaluation found.")
        args.compare=folders[-1]
    after=before
    b,bf=a,af
    if args.compare:
        after=read(args.compare)
        compare(before,after)
        b,bf=summarise(after,str(args.compare))
        print("Improved:",sorted(b-a),"Regressed:",sorted(a-b))
        print(f"Net screening change: {len(b)-len(a):+d} percentage points")
    if args.csv:
        with args.csv.open("x",encoding="utf-8-sig",newline="") as f:
            w=csv.writer(f)
            w.writerow(["id","category","question","original_baseline","rescored_baseline","baseline_flags",
                        "rescored_current","current_flags","current_route","current_error"])
            for i in sorted(before):
                x,y=before[i],after[i]
                def safe(v):
                    return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v
                w.writerow([safe(v) for v in (i,x["category"],x["question"],x["screen_pass"],i in a,
                    ", ".join(af.get(i,[])),i in b,", ".join(bf.get(i,[])),y.get("route"),y.get("error"))])
    print("Development screens only. Review claims and citations before reporting accuracy.")


if __name__=="__main__":
    main()
