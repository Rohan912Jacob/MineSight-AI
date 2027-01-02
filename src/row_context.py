"""Review single-header tables against row-labelled source evidence only."""
from collections import Counter
import re
from src.data_catalogue import norm
from src.table_semantics import clean, header, interpret_table, units
from src.table_validation import amounts

SCALES = {"mwmt":"Mt","mt":"Mt","kt":"kt","t":"t"}


def reference(cat, filename, company, page, title, label, period):
    """Match source identity and row text before looking at any quantity."""
    matches = []
    for r in cat.select(company=company,filename=filename,period=period):
        if r.metric in {"growth","guidance"} or r.upper_bound is not None:
            continue
        for s in r.sources:
            if s.page != page or s.origin!="SQLite":
                continue
            context, sep, row = s.evidence.partition("|")
            title_key = norm(title)
            if not sep or not norm(context).startswith(title_key+" "):
                continue
            # A longer label, including an ownership qualifier, must not match.
            if re.match(re.escape(norm(label))+r"\s+(?=[+−-]?\d+(?:[.,]\d+)*(?:\s|$))",norm(row)):
                matches.append(r)
                break
    return matches


def review(raw,cat,filename,company):
    if raw["method"]!="ruled" or len(raw["rows"])<2:
        return []
    h,*rows = [[clean(c) for c in line] for line in raw["rows"]]
    if not h or not h[0] or len(units(h[0]))!=1:
        return []
    unit = next(iter(units(h[0])))
    if unit not in SCALES:
        return []
    boundaries = [i for i,c in enumerate(h) if i and c]+[len(h)]
    spans = [(a,b,header(h[a])) for a,b in zip(boundaries,boundaries[1:])]
    periods = Counter(p for _,_,p in spans if p)
    labels = Counter(norm(r[0]) for r in rows if r)
    prior = interpret_table(raw)
    partial = {(p["row"],p["column"]) for p in prior["partial"]}
    complete = {(p["row"],p["column"]) for p in prior["proposals"]}
    output = []
    for i,row in enumerate(rows,2):
        if len(row)!=len(h) or not row[0] or labels[norm(row[0])]!=1:
            continue
        if re.search(r"\b(?:overburden|costs?|waste|grade|price|revenue)\b|[$%]",row[0],re.I):
            continue
        for left,right,period in spans:
            if not period or periods[period]!=1:
                continue
            matches = reference(cat,filename,company,raw["page"],h[0],row[0],period)
            if not matches:
                continue
            record = dict(page=raw["page"],row=i,label=row[0],period=period,
                          header=h[left],header_column=left+1,source_unit=unit,
                          status="review",reason="ambiguous row or span")
            populated = [j for j in range(left,right) if row[j]]
            if len(matches)!=1 or len(populated)!=1:
                output.append(record)
                continue
            j = populated[0]
            if (i,j+1) in complete:
                continue
            r = matches[0]
            amount = amounts(row[j])
            record.update(column=j+1,raw_value=raw["rows"][i-1][j],
                          source="partial" if (i,j+1) in partial else "recovered")
            if r.unit!=SCALES[unit] or not amount or amount[1] is not None:
                record["reason"]="unit or value format"
            elif amount[0]!=r.amount:
                record["reason"]="value difference"
            else:
                record.update(status="linked",reason="same report, page, heading, row, period and value",
                              commodity=r.product,metric=r.metric,operation=r.operation,basis=r.basis,
                              reference_unit=r.unit,reference_amount=str(r.amount))
            output.append(record)
    return output
