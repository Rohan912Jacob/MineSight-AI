"""Conservative metric interpretation. Retain original labels for manual review."""
import re

PRICE = re.compile(r"(?<!\w)((?:US|AU|A|C|NZ)?\$|USD|AUD)\s*/\s*(wmt|dmt|t|lb|oz|kg|kt)\b",re.I)
GRADE = re.compile(r"\b(mg|g|kg)\s*/\s*(t|tonne)\b",re.I)
KINDS = {"production":r"production|output|produced", "sales":r"sales?|sold",
         "shipments":r"shipments?|shipped", "ore mined":r"ore mined",
         "ore processed":r"ore processed"}
VOLUME = set(KINDS)


def metrics(text):
    return {key for key,rx in KINDS.items() if re.search(r"\b(?:"+rx+r")\d*\b",text,re.I)}


def classify(cell,title=""):
    label = cell["label"]
    heading = title+" "+cell["header"]
    text = label+" "+heading
    flags = [k for k in ("payable","hydrate","equivalent","recycled","primary")
             if re.search(r"\b"+k+r"\d*\b",label,re.I)]
    if re.search(r"\b(?:CuEq|ZnEq|AuEq|NiEq)\b",label,re.I) and "equivalent" not in flags:
        flags.append("equivalent")
    price = PRICE.search(text)
    grade = GRADE.search(text)
    currency = price or re.search(r"\$|\b(?:usd|aud|prices?|costs?|revenue)\d*\b",text,re.I)
    unit = cell["unit"]
    if currency:
        kind = "cost" if re.search(r"\bcosts?\b",text,re.I) else "price_or_currency"
        unit = "/".join(price.groups()) if price else None
    elif grade or re.search(r"\bgrade\b|/\s*(?:t|kt|kg|oz|lb)\b|\bper tonne\b",text,re.I):
        kind = "grade" if re.search(r"\bgrade\b",text,re.I) else "rate"
        unit = "/".join(grade.groups()) if grade else None
    elif re.search(r"\b(?:reserves?|resources?|capacity|recovery|inventory|stockpiles?)\b",label,re.I):
        kind = "unknown"
    else:
        kinds = metrics(label) or metrics(heading)
        kind = next(iter(kinds)) if len(kinds)==1 else "unknown"
    return dict(cell,metric=kind,unit=unit,qualifiers=flags,
                reporting_type="guidance" if cell["guidance"] else "actual")


def split(table):
    title = " ".join(r[0] for r in table.get("headers",[]) if r)
    table["non_volume"] = []
    for key in ("proposals","partial"):
        keep = []
        for cell in table[key]:
            item = classify(cell,title)
            if item["metric"] in VOLUME or item["metric"]=="unknown":
                keep.append(item)
            else:
                table["non_volume"].append(item)
        table[key] = keep
    return table
