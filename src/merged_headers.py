"""Conservative decoding of two-tier, period-based performance tables."""
import re
from decimal import Decimal

TOKEN = re.compile(r"(?:(v(?:s)?\.?)\s+)?((?:Q[1-4]\s*)?(?:FY\s*(?:\d{4}|\d{2})|(?:19|20)\d{2}))(e)?(?=\s|$)", re.I)
AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
BAND = re.compile(rf"({AMOUNT})\s*(?:-|–|—|to)\s*({AMOUNT})")
CHANGE = re.compile(rf"(?:[+−-]?{AMOUNT}\s*%|\({AMOUNT}\s*%\))")


def decode(rows):
    """Return None for unrelated layouts, [] for ambiguous merged layouts."""
    if len(rows)<3 or not rows[0] or not rows[1]:
        return None
    top, dates = rows[:2]
    starts = [i for i,s in enumerate(top) if s]
    if not starts or starts[0]!=0 or not any(re.search(
            r"\b(?:performance|production|output|shipments|guidance|forecast|actuals?)\b",
            top[i],re.I) for i in starts):
        return None
    if not any(len(TOKEN.findall(s))>1 for s in dates):
        return None
    if len(top)!=len(dates):
        return []
    columns = []
    for left,right in zip(starts,starts[1:]+[len(top)]):
        group = top[left]
        if re.search(r"\b(?:impact|costs?|variance|prices?|H[12])\b|[$%]", group, re.I):
            return []
        forecast = bool(re.search(r"\b(?:guidance|forecast|estimates?)\b",group,re.I))
        line = " ".join(s for s in dates[left:right] if s)
        tokens = list(TOKEN.finditer(line))
        if TOKEN.sub("",line).strip() or len(tokens)!=right-max(1,left):
            return []
        base = None
        for match in tokens:
            compare, period, estimate = match.groups()
            period = re.sub(r"^(Q[1-4])\s*",r"\1 ",period.upper()).replace("FY ","FY")
            if (estimate and not forecast) or (forecast and compare):
                return []
            if (re.search(r"\bquarter(?:ly)?\b",group,re.I) and not period.startswith("Q")) or (
                    re.search(r"\b(?:full year|annual)\b",group,re.I) and period.startswith("Q")):
                return []
            if compare:
                if not base or base==period or base.startswith("Q")!=period.startswith("Q"):
                    return []
            else:
                base = period
            columns.append(dict(group=group,period=base,comparison=period if compare else None,
                                guidance=forecast,token=match.group()))
    if len({(c["period"],c["comparison"],c["guidance"]) for c in columns}) != len(columns):
        return []
    return columns


def valid_row(row, columns):
    if len(row)!=len(columns)+1:
        return False
    for cell,col in zip(row[1:],columns):
        if cell in {"","-","—","–","NA","N/A"}:
            continue
        if col["comparison"]:
            if not CHANGE.fullmatch(cell):
                return False
        elif col["guidance"]:
            match = BAND.fullmatch(cell)
            if not match:
                return False
            low,high = (Decimal(x.replace(",","")) for x in match.groups())
            if low>high:
                return False
        elif not re.fullmatch(AMOUNT,cell):
            return False
    return True
