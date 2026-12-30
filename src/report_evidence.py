"""Locate complete statements in a single registered 2025 report chunk."""
import re


def topic(query, company):
    q = " ".join(query.casefold().split())
    def has(words):
        return re.search(r"\b(?:" + words + r")\b", q)

    if has(r"compare|versus|vs|rank|how many|forecast|guidance|q[12]|half|monthly"):
        return
    if any(y.replace(" ", "") not in {"2025", "fy25", "fy2025"}
           for y in re.findall(r"\b(?:fy\s*\d{2,4}|20\d\d)\b", q)):
        return
    if has(r"not asking|other than|except|excluding|instead of|versus|difference|how much money"):
        return
    if company == "Fortescue":
        if has("hematite") and has("c1") and has("costs?") and has("q4|fourth quarter") and has(
                r"why|drivers?|drove|attribute\w*|reasons?|explain\w*|reflect\w*|caused"):
            if not has(r"annual|full year|revenue|q3|year on year|yoy"):
                return "cost"
        if has("q3|q4|quarter|why|write down|impairment|capex|costs?|timing|when"):
            return
        if has("arizona hydrogen|pem50") and has("assets?|land|sale|sold|repurpos\\w*"):
            return "sale" if has("sale|sold") else "assets"
        if has("projects?") and has("energy|hydrogen") and has(r"discontinu\w*|cancel\w*|not proceed|stopped|abandoned"):
            return "projects"
    if company == "Rio Tinto":
        if has("bell bay") and has("power|hydro|electricity") and has(
                r"unresolved|pending|negotiat\w*|discuss\w*|agreement|contract|extension"):
            if not has("price|cost|capacity|amount|why"):
                return "power"
        if has("bauxite") and has("annual|full year") and has("record") and has(
                r"why|drove|drivers?|explain\w*|reflect\w*|contributed|behind") and not has("q3|q4|quarter|shipments?"):
            return "bauxite"
    if company == "BHP" and has(r"why|how|explain\w*|drove|drivers?|caused|operational change|contributed"):
        if has("spence") and has("q4|fourth quarter") and has("production|output") and not has(
                "annual|full year|escondida|samarco|antamina|costs?"):
            return "spence"
        if has("samarco") and has("production|output") and has(r"increase\w*|growth|improve\w*") and not has(
                "q3|q4|quarter|waio|costs?|spence"):
            return "samarco"


# A match supplies the passage itself. Require context on the same side of any gap.
DECISION = (r"Fortescue has determined that the Arizona Hydrogen Project "
            r"[^.•]{1,80}and (?:the )?PEM50 Project [^.•]{1,90}will not proceed\.")
RULES = {
    "power": ("Bell Bay power supply",
              r"(?P<quote>At the Bell Bay smelter[^.•]{1,240}extension[^.•]{1,150}contract[^.•]{0,130}\. "
              r"We continue [^.•]{1,150}Hydro Tasmania[^.•]{1,150}new power agreement\.)"),
    "cost": ("Q4 FY25 Hematite C1 cost",
             r"(?P<quote>Hematite C1 cost of US\$\d+\.\d+/wmt in Q4 FY25 was [^.•]{1,90}"
             r"lower than the previous quarter reflecting [^.•]{1,120}\.)"),
    "projects": ("Energy project decisions", rf"(?P<quote>{DECISION})"),
    "bauxite": ("Annual bauxite production",
                r"\bBauxite • Q4: [^•]{1,320}• (?P<quote>Full year 2025: new annual production record "
                r"of [\d.]+ Mt reflected [^.•]{1,160}\.)"),
    "spence": ("Spence quarterly production",
               r"Q3 FY25 [\d,.]+ kt.{0,12}Copper SA achieved [^.•]{1,100}in Q4\. "
               r"(?P<quote>Spence production (?:also )?increased driven by [^.•]{1,100}\.)"),
    "samarco": ("Samarco production",
                r"(?P<quote>The ramp[ -]up of the second concentrator at Samarco [^.•]{1,150}"
                r"contributed to [^.•]{0,80}iron ore production\.)"),
}
for key in ("assets", "sale"):
    RULES[key] = ("Energy project assets", rf"(?P<quote>{DECISION}" +
                  r" An assessment is underway to repurpose the assets and the land\.)")


def extract(query, company, docs, metadata, direct):
    kind = topic(query, company)
    if not kind:
        return
    reports = [(name, doc) for name, doc in docs.items() if doc.get("company") == company]
    if len(reports) != 1 or str(reports[0][1].get("financial_year")) != "2025":
        return
    filename, doc = reports[0]
    title, pattern = RULES[kind]
    matches = {}
    for index, row in enumerate(metadata):
        if (row.get("filename") != filename or row.get("content_type") != "text"
                or not row.get("page_number") or row.get("company", company) != company):
            continue
        for part in re.split(r"\[\s*(?:…|\.{3})\s*\]", row.get("text") or ""):
            for match in re.finditer(pattern, " ".join(part.split()), re.I):
                excerpt = match["quote"]
                matches.setdefault(excerpt, dict(row, index=index, rank=1, score=None,
                                                  company=company, text=excerpt))
    if len(matches) != 1:
        return  # Existing retrieval can still find other evidence.
    excerpt, source = next(iter(matches.items()))
    note = ""
    if kind == "sale":
        note = ("The passage describes an assessment to repurpose the assets. "
                "It does not establish a completed sale or a sale price. [1]\n\n")
    answer = (f"**{title}** · {company} · 2025\n\n{note}> {excerpt} [1]\n\n"
              f"**Source** — {doc.get('title') or filename}, page {source['page_number']}.")
    return dict(direct(answer), engine="evidence_extract", route="evidence_extract",
                sources=[source], validation="single report passage")
