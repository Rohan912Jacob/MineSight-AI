"""Review local PDF headings. Never propagate ownership from another table."""
import re
from decimal import Decimal
from src.operation_context import clean, RESET
from src.operation_links import names, exact


def match_heading(text, refs):
    text = clean(text)
    key = exact(text,refs)
    if key:
        return key
    m = re.fullmatch(r"(.+?)\s*\((\d+(?:\.\d+)?)\s*%\s+(?:share|interest|ownership)"
                     r"(?:\s*[,;–-]\s*non[- ]operated)?\)(?:\d{1,2}|[*†])?",text,re.I)
    if m:
        key = exact(m[1],refs)
        if key and Decimal(m[2])==Decimal(refs[key][0]["share_percent"]):
            return key
    return None


def above(page, table, tables):
    x0,y0,x1,_ = table["bbox"]
    floor = max([y0-90]+[t["bbox"][3] for t in tables if t["page"]==table["page"]
                         and t["bbox"][3]<=y0 and t["bbox"][0]<x1 and t["bbox"][2]>x0])
    lines = []
    for block in page.get_text("dict",flags=0)["blocks"]:
        for line in block.get("lines",[]):
            a,b,c,d = line["bbox"]
            if floor-1<=b and d<=y0+3 and x0-16<=a<x1 and c>x0:
                text = clean("".join(s["text"] for s in line["spans"]))
                if text:
                    lines.append((d,text))
    lines.sort(reverse=True)
    if not lines or (len(lines)>1 and abs(lines[0][0]-lines[1][0])<3):
        return None
    return lines[0][1]


def add_captions(pdf, tables, rows):
    refs = names(tables)
    diagnostics = []
    for t in tables:
        group = [r for r in rows if (r["page"],r["table"])==(t["page"],t["table"])]
        if not group or any(r["section_context"] or r["operation_link"] for r in group):
            continue
        if not any("share" in clean(" ".join(h)).casefold() for h in t.get("headers",[])):
            continue
        text = above(pdf[t["page"]-1],t,tables)
        diagnostics.append((t["page"],t["table"],(text or "")[:100]))
        key = match_heading(text,refs) if text else None
        if not key:
            continue
        for i,line in enumerate(t["raw_rows"][len(t["headers"]):],len(t["headers"])+1):
            if (not line or not clean(line[0]) or RESET.search(clean(line[0]))
                    or not any(re.search(r"\d",v or "") for v in line[1:])
                    or re.search(r"\b(?:share|ownership|interest|basis)\b",line[0],re.I)):
                break
            for r in group:
                if r["row"]==i:
                    r["operation_link"]=dict(method="pdf_caption",local_text=text,
                        operation_candidate=refs[key][0]["operation_candidate"],
                        status="unverified",references=[{k:v[k] for k in
                        ("page","table","heading_row","heading")} for v in refs[key]])
    return diagnostics
