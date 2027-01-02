"""Attach explicit table section evidence. Never rescale reported quantities."""
from decimal import Decimal
import re

SHARE = re.compile(
    r"(?P<name>[^()%]{2,80}?)\s*\(\s*(?P<pct>\d{1,3}(?:\.\d+)?)\s*"
    r"(?:%|per cent)\s+(?:share|interest|ownership|owned)\s*\)"
    r"(?:\s*(?:\d{1,2}|\([a-z]\)|[*†]))?", re.I)
STOP = re.compile(r"\b(?:total|subtotal|group|consolidated|combined|notes?|guidance|"
                  r"production|sales|shipments?|grade|costs?|prices?|basis|output|"
                  r"processed|mined|revenue|forecast|variance|change|FY\d+)\b", re.I)
RESET = re.compile(r"^(?:sub[- ]?total|total|group|combined|consolidated|notes?|"
                   r"guidance|source|footnotes?)\b",re.I)


def clean(text):
    return " ".join((text or "").split())


def section(text, row):
    text = clean(text)
    match = SHARE.fullmatch(text)
    if not match or Decimal(match["pct"])>100:
        return None
    name = match["name"].strip()
    if not any(c.isalpha() for c in name) or STOP.search(name) or re.search(r"[:;/=]",name):
        return None
    return dict(operation_candidate=name,share_percent=match["pct"],
                heading=text,heading_row=row,scope_status="unverified")


def scopes(grid):
    active = None
    mapping = {}
    for n,raw in enumerate(grid,1):
        cells = [clean(c) for c in raw]
        populated = [c for c in cells if c]
        first = cells[0] if cells else ""
        # A new standalone heading always supersedes the previous section.
        if not populated:
            active = None
            continue
        if len(populated)==1 or not any(re.search(r"\d",x) for x in cells[1:]):
            active = section(" ".join(populated),n)
            continue
        if len(populated)==2 and populated[1].startswith("(") and "%" in populated[1]:
            active = section(" ".join(populated),n)
            continue
        if not first or RESET.search(first):
            active = None
            continue
        # A heading merged into the first data cell needs a real line boundary.
        lines = [clean(line) for line in raw[0].splitlines() if clean(line)]
        if len(lines)>1 and section(lines[0],n):
            active = section(lines[0],n)
            first = " ".join(lines[1:])
        if (re.search(r"(?:%|per cent)\s*(?:share|interest|ownership|owned|basis)",first,re.I)
                or RESET.search(first) or re.search(r"\b(?:FY\d{2,4}|Q[1-4])\b",first,re.I)):
            active = None
            continue
        if active:
            mapping[n] = active.copy()
    return mapping


def attach(table,grid):
    mapping = scopes(grid)
    for key in ("proposals","partial","non_volume","comparisons"):
        for cell in table.get(key,[]):
            cell["section_context"] = mapping.get(cell["row"])
    return table
