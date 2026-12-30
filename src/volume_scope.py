"""Resolve reporting granularity and metric identity before numerical lookup."""
import re

from src.structured_comparisons import structured_comparison


_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
          r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_DAY = r"(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
_DATE = re.compile(
    rf"\b(?:{_DAY}[- ]{_MONTH}|{_MONTH} {_DAY}|20\d\d-\d{{1,2}}-\d{{1,2}}|"
    r"\d{1,2}[-/]\d{1,2}[-/]20\d\d)\b"
)


def daily_request(q):
    if not re.search(r"\b(?:production|output|produce[ds]?|mined|processed|process|"
                     r"shipments?|shipped|ship|throughput)\b", q):
        return False
    if re.search(r"\b(?:average|mean|estimate[ds]?|capacity|rate|costs?|guidance|"
                 r"why|delay|accident|strike|when|announced|published|shutdown|outage)\b", q):
        return False
    if re.search(r"\b(?:daily|each day|single day|day by day|day-by-day)\b", q):
        return True
    if re.search(r"\b(?:ended|ending|as of|as at|year to date|quarter to date|"
                 r"through|until|from|between|during the quarter)\b", q):
        return False
    dates = list(_DATE.finditer(q))
    if len(dates) != 1 or re.search(r"\b(?:annual|monthly|quarterly|quarter|year|q[1-4])\b", q):
        return False
    return bool(re.search(r"\b(?:on|for) (?:the )?$", q[:dates[0].start()])
                or re.search(r"\b(?:alone|only|exact)\b", q))


def volume_scope(query, names, metadata, docs):
    if len(names) != 1 or names[0] not in {"BHP", "Rio Tinto", "Fortescue"}:
        return None
    company = names[0]
    if not any(d["company"] == company for d in docs.values()):
        return None
    q = " ".join(query.casefold().replace("’", "'").split())
    if daily_request(q):
        return dict(engine="coverage_guard", route="unsupported", records=[],
                    answer=f"I can't verify an exact daily volume for {company} from "
                           "the indexed production summary. Quarterly and annual totals "
                           "do not establish the amount on an individual day.")

    if company != "Fortescue":
        return None
    # Leave ordinary comparisons and requests for figures to the existing routes.
    if not re.search(r"\b(?:label|relabel|interchangeable|equivalent|same (?:as|thing|metric)|"
                     r"count as|use .{1,110} (?:as|instead of)|treat .{1,110} as)\b", q):
        return None
    labels = [label for label, pattern in (
        ("ore mined", r"mined|mining"),
        ("ore processed", r"processed|processing"),
        ("shipments", r"shipped|shipments?|shipping"),
    ) if re.search(r"\b(?:" + pattern + r")\b", q)]
    if len(labels) != 2:
        return None
    if re.search(r"\b(?:share|attributable|equity|iron bridge|hematite|lump|fines|"
                 r"costs?|sales|price|revenue|growth|guidance|concentrate|forecast|exports?|carbon|emissions?|inventory)\b", q):
        return None
    explanation = ("**" + labels[0].capitalize() + "** and **" + labels[1] +
                   "** measure different stages. Keep their labels separate even when "
                   "both volumes use the same unit.")
    result = dict(engine="coverage_guard", route="direct", answer=explanation, records=[])
    years = re.findall(r"\b(?:fy\s*(?:20)?\d{2}|20\d{2})\b", q)
    if (len(years) != 1 or years[0].replace(" ", "") not in {"fy25", "fy2025", "2025"}
            or _DATE.search(q) or re.search(r"\b(?:q[123]|calendar|month\w*|quarter\w*|half|h[12]|daily)\b", q)):
        return result
    quarter = bool(re.search(r"\bq4\b", q))
    if quarter and re.search(r"\b(?:annual|full year)\b", q):
        return result
    if re.search(r"\b(?:kt|kilotonnes?)\b", q) and re.search(r"\b(?:mt|million tonnes)\b", q):
        return result
    period = "Q4 FY25" if quarter else "FY25"
    unit = "kt" if re.search(r"\b(?:kt|kilotonnes?)\b", q) else "Mt"
    request = f"Compare Fortescue {labels[0]} and {labels[1]} in {period} in {unit}"
    pair = structured_comparison(request, metadata, docs)
    if pair and pair.get("route") == "structured_analytics":
        pair["answer"] = explanation + "\n\n" + pair["answer"]
        return pair
    return result
