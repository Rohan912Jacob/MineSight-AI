"""Conservative screening of original proposals. Never publish facts."""
import re
from decimal import Decimal
from src.operation_context import section
from src.metric_semantics import metrics, VOLUME, PRICE
from src.table_semantics import clean, VALUE, units, header

TITLE = re.compile(
    r"(?:(?:group|quarterly|annual|average) )?"
    r"(production|sales|shipments|reali[sz]ed prices?|guidance)"
    r"(?: (summary|overview|results|guidance|forecast|volumes))?"
    r"(?:\s*(?:\d{1,2}|\(\d{1,2}\)|[*†]))?", re.I)
RISK = re.compile(r"\b(?:capacity|inventor\w*|reserves?|resources?|recovery|stockpiles?|"
                  r"ownership|interest|costs?|revenue|grade|margin|waste|emissions|"
                  r"change|growth|ratio|target|share)\b", re.I)


def linked_scope(row, title):
    """Recognise scope text only for a cross-checked, explicitly labelled volume."""
    link = row.get("operation_link") or {}
    kind = row["metric"]
    if (kind not in VOLUME or metrics(row["label"]) != {kind}
            or row.get("section_context") or link.get("method") != "pdf_caption"
            or clean(link.get("local_text")).lower() != title
            or not link.get("references")):
        return False
    # Keep non-operated in the evidence. Strip it only for the section parser.
    plain = re.sub(r"\s*[,;–-]\s*non[- ]operated\s*(?=\))", "", title)
    scope = section(plain, 0)
    name = clean(link.get("operation_candidate")).casefold()
    if (not scope or scope["operation_candidate"].casefold() != name
            or RISK.search(name) or Decimal(scope["share_percent"]) <= 0):
        return False
    for ref in link["references"]:
        other = section(ref.get("heading"), 0)
        if (not other or other["operation_candidate"].casefold() != name
                or Decimal(other["share_percent"]) != Decimal(scope["share_percent"])):
            return False
    return True


def semantic(row, title):
    """Propose a metric and reporting type separately from the original."""
    issues = []
    kind, reporting = row["metric"], row["reporting_type"]
    title = clean(title).lower()
    match = TITLE.fullmatch(title)
    subject = match[1] if match else ""
    label = clean(row["label"])
    raw = clean(row["raw_value"])
    unit = row["unit"]
    local = label + " " + row["header"]
    signals = metrics(local)
    if subject in VOLUME:
        signals.add(subject)
    if kind in VOLUME:
        signals.add(kind)
    if not match:
        signals.update(metrics(title))
    # Only exempt the caption. Never adjust quantities or assign ownership.
    scope_title = linked_scope(row, title)
    title_risk = RISK.search(title) or re.search(r"%|\b(?:owned|per cent)\b", title)
    blocked = bool(RISK.search(local) or (title_risk and not scope_title))
    if "%" in raw or "%" in row["header"] or unit == "%" or re.search(r"\b(?:ownership|interest|share)\b", label, re.I):
        issues.append("percentage or ownership")
    if (kind == "price_or_currency" and (not PRICE.search(local) or
            "/".join(PRICE.search(local).groups()) != unit)):
        issues.append("currency unit uncertain")
    if not VALUE.fullmatch(raw) or not unit:
        issues.append("invalid quantity or unit")
    if len(signals) > 1 or (signals and kind not in VOLUME | {"unknown"}):
        issues.append("conflicting metric")
    if subject.startswith("reali"):
        if kind == "price_or_currency" and PRICE.search(local) and not signals and not blocked:
            kind = "realised_price"
        else:
            issues.append("price heading conflict")
    elif kind == "unknown" and subject in VOLUME and not blocked and not issues:
        if unit in {"t", "kt", "Mt", "kg", "oz", "wmt", "M wmt"} and not re.search(
                r"[$/%]|\b(?:price|per)\b", local, re.I):
            kind = subject
    if kind in VOLUME:
        if blocked or re.search(r"[$/]|\b(?:prices?|per|rates?)\b", local+" "+title, re.I):
            issues.append("volume context conflict")
        expected = {"t": {"t", "tonnes"}}.get(unit, {str(unit).lower().replace(" ", "")})
        found = units(re.sub(r"\b100\s*%", "", local))
        if len(found) != 1 or not found <= expected:
            issues.append("unit needs confirmation")
    if kind == "unknown":
        issues.append("unknown metric")
    if re.search(r"\b(?:guidance|forecast)\b", title+" "+local, re.I):
        if re.search(r"\b(?:actuals?|versus|vs)\b", title+" "+local, re.I) or (
                not match and reporting == "actual" and ("guidance" in title or "forecast" in title)):
            issues.append("mixed reporting types")
        elif match or re.search(r"\b(?:guidance|forecast)\b", local, re.I):
            reporting = "guidance"
    return kind, reporting, issues


def norm(text):
    return "".join(text.casefold().split())


def spans(words, text):
    """Exact sequences on a single baseline, including multiword ranges."""
    target = norm(text)
    if not target:
        return
    for x, y, right, token in words:
        if not target.startswith(token):
            continue
        joined = token
        for a, b, end, part in words:
            if joined == target:
                break
            if a < right - 0.5 or abs(b-y) > 3:
                continue
            if a-right > 18:
                break
            joined += part
            right = end
        if joined == target:
            yield x, y, right


def geometry(page, table, row):
    """Require one intersection of a row label and an aligned period heading."""
    x0, y0, x1, y1 = table["bbox"]
    words = sorted((a, (b+d)/2, c, norm(text)) for a,b,c,d,text,*_ in page.get_text("words")
                   if x0 <= (a+c)/2 <= x1 and y0 <= (b+d)/2 <= y1 and norm(text))
    values = list(spans(words, row["raw_value"]))
    labels = list(spans(words, row["label"]))
    # Repeated labels must agree with the order in the extracted grid.
    indices = [i for i,line in enumerate(table["raw_rows"],1)
               if line and norm(line[0] or "") == norm(row["label"])]
    if len(indices) != len(labels) or row["row"] not in indices:
        return None
    labels = [sorted(labels, key=lambda s:s[1])[indices.index(row["row"])]]
    periods = list(spans(words, row["period"]))
    if header(row["header"]) != row["period"]:
        return None
    hits = []
    for x,y,end in values:
        for a,b,c in labels:
            if c >= x or abs(b-y) > 4:
                continue
            for left,top,right in periods:
                if top < y-4 and max(left,x) <= min(right,end):
                    hits.append(dict(value=[x,y,end], label=[a,b,c], period=[left,top,right]))
    return hits[0] if len(hits)==1 else None
