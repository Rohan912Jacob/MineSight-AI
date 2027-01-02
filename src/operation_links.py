"""Report-local operation name candidates. Never transfer ownership or amounts."""
from collections import defaultdict
from decimal import Decimal
import re
from src.operation_context import clean, section, RESET


def names(tables):
    refs = defaultdict(list)
    for t in tables:
        for n,row in enumerate(t["raw_rows"],1):
            text = clean(" ".join(x or "" for x in row))
            ref = section(text,n)
            if ref:
                refs[ref["operation_candidate"].casefold()].append(
                    dict(page=t["page"],table=t["table"],**ref))
    # Do not pick among conflicting declarations.
    return {k:v for k,v in refs.items() if len({Decimal(x["share_percent"]) for x in v})==1}


def exact(text, refs):
    label = clean(text).casefold()
    # Match a declared name before stripping units or attached footnotes.
    # A spaced number may be part of an operation name (e.g. Plant 2).
    suffix = (r"(?:\s*\((?:non[- ]operated|operated|[a-z]|kt|mt|t|koz|oz|"
              r"kwmt|kdmt|wmt|dmt|m wmt)\)|\d{1,2}(?!\d)|[*†])*")
    hits = [key for key in refs if re.fullmatch(re.escape(key)+suffix,label)]
    return hits[0] if len(hits)==1 else None


def links(table, refs):
    active = None
    result = {}
    for n,row in enumerate(table["raw_rows"],1):
        text = clean(" ".join(x or "" for x in row))
        label = clean(row[0]) if row else ""
        if not text or RESET.search(text):
            active = None
            continue
        if not any(clean(x) for x in row[1:]):
            key = exact(text,refs)
            active = (key,n,text) if key else None
            continue
        if not label:
            active = None
            continue
        if not any(re.search(r"\d",x or "") for x in row[1:]):
            active = None
            continue
        lines = [clean(x) for x in row[0].splitlines() if clean(x)]
        embedded = {key for key in refs if re.search(
            r"(?<!\w)"+re.escape(key)+r"(?!\w)",label.casefold())}
        key = exact(lines[0],refs)
        if len(embedded)>1 or (embedded and not key) or re.search(
                r"\b(?:share|interest|ownership|owned|basis|FY\d+)\b",label,re.I):
            active = None
            continue
        if key:
            active = None
            match = (key,n,lines[0])
        else:
            match = active
        if match:
            key,source_row,source_text = match
            result[n] = dict(operation_candidate=refs[key][0]["operation_candidate"],
                             local_row=source_row,local_text=source_text,
                             method="row_name" if source_row==n else "section_name",
                             references=[{k:r[k] for k in ("page","table","heading_row","heading")}
                                         for r in refs[key]],status="unverified")
    return result


def annotate(tables, rows):
    refs = names(tables)
    maps = {(t["page"],t["table"]):links(t,refs) for t in tables}
    return [dict(c,operation_link=None if c.get("section_context") else
                 maps[c["page"],c["table"]].get(c["row"])) for c in rows]
