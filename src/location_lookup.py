"""Conservative name repair and evidence for the June 2025 location question."""
import hashlib
import re
import pymupdf
from src.document_manager import report_path
from src.query_router import COMPANY_ALIASES, normalise_query


def repair(text):
    # Only append/remove the possessive s on a known name, never fuzzy-match substrings.
    aliases = {a.lower() for group in COMPANY_ALIASES.values() for a in group}
    fixes = {a + "s": a for a in aliases if not a.endswith("s") and a+"s" not in aliases}
    if not fixes:
        return text
    pattern = r"\b(?:" + "|".join(map(re.escape, sorted(fixes,key=len,reverse=True))) + r")\b"
    return re.sub(pattern, lambda m: m.group()[:-1] + "'s", text, flags=re.I)


def location_request(text):
    q = normalise_query(text)
    return bool(re.search(r"\b(where|location|locations|located|situated)\b",q)
                and re.search(r"\b(mines?|mine sites?|mining operations|operations)\b",q))


def location_answer(query, selected):
    if len(selected)!=1 or selected[0]["company"]!="Fortescue" or not location_request(query):
        return None
    q=normalise_query(query)
    # Named sites, geographic filters, mixed questions and other periods stay with retrieval.
    allowed=set(("could would can you please give tell show me list what are is where the "
                 "location locations of all fortescue fmg mines mine sites operations mining "
                 "located situated their its in 2025 fy25 iron ore and provide for do they have").split())
    if set(q.split())-allowed:
        return None
    doc=selected[0]
    if str(doc.get("financial_year"))!="2025" or not doc.get("document_id"):
        return None
    try:
        data=report_path(doc).read_bytes()
        if hashlib.sha256(data).hexdigest()!=doc["document_id"]:
            raise ValueError
        with pymupdf.open(stream=data,filetype="pdf") as pdf:
            if len(pdf)!=5:
                return None
            page=" ".join(pdf[2].get_text().split())
    except (ValueError, OSError, RuntimeError):
        return "I couldn’t verify the registered Fortescue PDF. Check the file in Document Management."
    if not page.startswith("FORTESCUE | JUNE 2025 QUARTERLY PRODUCTION REPORT Page 3 of 5"):
        return None
    match=re.search(r"operating in the ([A-Za-z ]+?) with a focus on near[- ]mine exploration at the ([A-Za-z ]+?) and ([A-Za-z ]+?), together with infill drilling at ([A-Za-z ]+?) and ([A-Za-z ]+)\.",page)
    if not match:
        return None
    region,hub,site,first,second=match.groups()
    return (f"Fortescue’s June 2025 quarterly report places **{hub}** and **{site}** "
            f"in the **{region}**. It does not provide a complete list of operating mines and their locations.\n\n"
            f"The report also mentions drilling at {first} and {second}. This passage does not establish that either is an operating mine.\n\n"
            "Source · Fortescue, June 2025 Quarterly Production Report, p. 3, Minerals exploration.")
