"""Propose labelled cells for manual review only. Preserve original coordinates."""
import re
from src.metric_semantics import split
from src.merged_headers import decode, valid_row

PERIOD = re.compile(r"\b(?:Q[1-4]\s*)?(?:FY\s*(?:\d{4}|\d{2})|(?:19|20)\d{2})\b", re.I)
UNIT = re.compile(r"(?<!\w)(M\s*wmt|wmt|Mt|kt|tonnes|t|kg|oz)(?:\d{1,2})?(?!\w)|%", re.I)
PRODUCTS = ("iron ore","copper","cobalt","nickel","zinc","gold","silver","bauxite",
            "primary aluminium","recycled aluminium","aluminium","alumina","potash",
            "steelmaking coal","energy coal","coal","lithium carbonate equivalent",
            "lithium","borates","titanium dioxide slag","manganese","tin","lead")
PRODUCT = re.compile(r"\b("+"|".join(sorted(PRODUCTS,key=len,reverse=True))+r")\d{0,2}\b",re.I)
NUM = r"[+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
VALUE = re.compile(rf"(?:{NUM}|\({NUM}\))(?:\s*(?:-|–|—|to)\s*{NUM})?\s*%?$")


def clean(s):
    return " ".join((s or "").split())


def units(s):
    s = re.sub(r"\bwet million tonnes\b|\bmillion wet metric tonnes\b", "Mwmt", s, flags=re.I)
    s = re.sub(r"\bmillion (?:metric )?tonnes\b", "Mt", s, flags=re.I)
    s = re.sub(r"(?:['‘’]000|thousand) (?:metric )?tonnes\b", "kt", s, flags=re.I)
    if re.search(r"\b(?:000|billion|million|thousand)\b", s, re.I):
        return {"unknown scale"}
    return {re.sub(" ", "", m.group(1)).lower() if m.group(1) else "%"
            for m in UNIT.finditer(s)}


def products(s):
    return {m.group(1).lower() for m in PRODUCT.finditer(s)}


def header(s):
    found = PERIOD.findall(s)
    if len(found)!=1 or re.search(r"\b(?:vs?|versus|var|change|growth|yoy)\b|%|\bH[12]\b|\b(?:half|quarter)\b",s,re.I):
        return None
    period = re.sub(r"^(Q[1-4])\s*",r"\1 ",found[0].upper()).replace("FY ","FY")
    # Reject unresolved dates, ranges and other qualifiers.
    rest = UNIT.sub("",PERIOD.sub("",s))
    if re.sub(r"\b(?:guidance|actual|annual|production|full year|forecast)\d*\b|[ ()*]", "",rest,flags=re.I):
        return None
    return period


def interpret_table(table):
    result = dict(page=table["page"],bbox=table["bbox"],method=table["method"],
                  status="unverified", proposals=[], partial=[], skipped={}, labels=[])
    def skip(reason):
        counts = result["skipped"]
        counts[reason] = counts.get(reason,0)+1
    if table["method"]!="ruled":
        skip("no verified header alignment")
        return split(result)
    rows = [[clean(c) for c in row] for row in table["rows"]]
    start = next((i for i,r in enumerate(rows) if r and r[0] and
                  any(VALUE.fullmatch(c) and not PERIOD.fullmatch(c) for c in r[1:])),None)
    columns = decode(rows)
    if columns is not None:
        result["headers"] = table["rows"][:2]
        if not columns:
            skip("ambiguous merged layout")
            return split(result)
        result["merged_columns"] = columns
        result["comparisons"] = []
        start = 2
    if not start or start>4:
        skip("uncertain header boundary")
        return split(result)
    title = " ".join(r[0] for r in rows[:start] if r)
    result["headers"] = table["rows"][:start]
    for i,row in enumerate(rows[start:],start):
        if not row or not row[0]:
            skip("missing label")
            continue
        if any(PERIOD.search(c) and not VALUE.fullmatch(c) for c in row[1:]):
            skip("possible new header")
            break
        if columns and not valid_row(row,columns):
            skip("merged row type mismatch")
            continue
        label = row[0]
        if re.search(r"\d+\s+\d+\s+\d+",label):
            skip("merged row label")
            continue
        names = products(label) or products(title)
        result["labels"].append(dict(row=i+1,label=label,products=sorted(names)))
        for j,value in enumerate(row[1:],1):
            if not value or value in {"—","-","NA"}:
                continue
            if columns:
                col = columns[j-1]
                if value in {"–","N/A"}:
                    continue
                if col["comparison"]:
                    result["comparisons"].append(dict(row=i+1,column=j+1,label=label,
                        period=col["period"],against=col["comparison"],unit="%",
                        raw_value=table["rows"][i][j]))
                    continue
            if not VALUE.fullmatch(value):
                skip("mixed cell")
                continue
            parts = []
            for h in ([] if columns else rows[:start]):
                if j>=len(h):
                    continue
                k=j
                # Only cross entirely empty spacer columns, never another data column.
                while k>1 and not h[k] and not any(len(r)>=k and r[k-1] for r in rows[start:]):
                    k-=1
                if h[k]:
                    parts.append(h[k])
            column = (col["group"]+" "+col["token"]) if columns else " ".join(parts)
            when = col["period"] if columns else header(column)
            if not when:
                skip("ambiguous period or comparison")
                continue
            measure = units(column) | units(re.sub(r"\b100\s*%", "", label))
            if not measure:
                measure = units(title)
            if len(measure)!=1 or "unknown scale" in measure or "%" in measure or "%" in value:
                skip("unit unclear or percentage")
                continue
            unit = next(iter(measure))
            destination = "proposals" if len(names)==1 else "partial"
            if destination == "partial":
                skip("commodity unclear")
            result[destination].append(dict(row=i+1,column=j+1,label=label,
                period=when,header=column,commodity=next(iter(names)) if len(names)==1 else None,
                unit={"mt":"Mt","mwmt":"M wmt","tonnes":"t"}.get(unit,unit),
                guidance=col["guidance"] if columns else bool(re.search(r"guidance|forecast",column+" "+title,re.I)),
                raw_value=table["rows"][i][j]))
    return split(result)
