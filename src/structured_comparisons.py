"""Read-only group copper comparisons for MineSight 8.12C."""

import re
from decimal import InvalidOperation

from src.analytics_data import fmt, load_facts, observations


# Only handle explicit group comparisons supported by the current dashboard.
# Other metrics, assets, financial bases and time windows stay with the router.
BASES = {"BHP": "reported", "Rio Tinto": "consolidated"}
WORDS = set("""
    please compare comparison show give me the a of in for on between and
    vs versus with how did do does differ bhp rio tinto riotinto group
    annual year full copper production output guidance growth rates rate
    percentage percent per cent yoy over kt mt kilotonnes million tonnes
    2025 2026
""".split())


def comparison_spec(question):
    text = question.casefold().replace("’", "'")
    text = re.sub(r"\b(bhp|tinto|riotinto)'s\b", r"\1", text)
    text = re.sub(r"\brio\s+tinto\b", "riotinto", text)
    if re.search(r"[^a-z0-9\s%.,?!-]", text):
        return None
    words = set(re.findall(r"[a-z0-9]+|%", text))
    if words - WORDS - {"%"} or not {"bhp","riotinto","copper"} <= words:
        return None
    if not words.intersection({"compare","comparison","vs","versus","differ","show","give"}):
        return None
    years = words & {"2025","2026"}
    mass = words & {"kt","mt","kilotonnes","million","tonnes"}
    if "growth" in words and "guidance" not in words and years == {"2025"} and not mass:
        return "Annual growth", "growth", "%"
    if ("guidance" in words and years == {"2026"}
            and not words.intersection({"growth","%","percent","percentage","rate","rates","yoy","cent"})):
        if mass <= {"kt","kilotonnes"}:
            return "2026 guidance", "guidance", "kt"
        if mass in ({"mt"}, {"million","tonnes"}):
            return "2026 guidance", "guidance", "Mt"
    return None


def build_comparison(spec, facts):
    view, metric, unit = spec
    relevant = [f for f in facts if f["company"] in BASES
                and f["product"] == "Copper" and f["operation"] == "Group"
                and f["metric"] == metric and f["basis"] == BASES[f["company"]]]
    rows = observations(relevant, view, unit)
    selected = []
    missing = []
    lines = [
        f"### Copper · {view}",
        "| Company | Period | Period end | Basis | Value | Source |",
        "|---|---|---|---|---:|---|",
    ]
    for company in BASES:
        matches = [r for r in rows if r["company"] == company]
        if len(matches) != 1:
            reason = "Unavailable" if not matches else "Conflicting records"
            missing.append(company)
            lines.append(f"| {company} | — | — | — | {reason} | — |")
            continue

        r = matches[0]
        value = r["value"]
        if not value.is_finite():
            raise ValueError("Invalid numerical observation")
        if metric == "growth":
            display = ("+" if value > 0 else "") + fmt(value) + "%"
        else:
            high = r["high"]
            if high is None or not high.is_finite() or not 0 <= value <= high:
                raise ValueError("Invalid guidance range")
            display = f"{fmt(value)}–{fmt(high)} {unit}"
        lines.append(f"| {company} | {r['period']} | {r['ending']} | {r['basis']} | {display} | {r['source']} |")
        selected.append(r)

    if missing:
        lines += ["", "A complete comparison is unavailable. No operation-level figures have been substituted."]
    elif metric == "growth":
        left, right = selected
        gap = left["value"] - right["value"]
        if gap:
            winner = left if gap > 0 else right
            points = "point" if abs(gap) == 1 else "points"
            lines += ["", f"**{winner['company']}** had the higher annual growth rate by **{fmt(abs(gap))} percentage {points}**."]
        else:
            lines += ["", "Both companies reported the same annual growth rate."]
    else:
        lines += ["", "The ranges are company guidance, not actual production."]

    lines += ["", "BHP uses a June year-end and Rio Tinto uses December. Their reporting bases differ."]
    return dict(answer="\n".join(lines), records=selected, commodity="Copper",
                metric=metric, unit=unit, missing_companies=missing,
                route="structured_analytics" if not missing else "unsupported",
                engine="sqlite", intent="comparison")


def structured_comparison(question, metadata, docs):
    spec = comparison_spec(question)
    if not spec:
        return None
    for company in BASES:
        if not any(d["company"] == company and str(d.get("financial_year")) == "2025"
                   for d in docs.values()):
            return None
    try:
        facts, warnings = load_facts(metadata=metadata)
        data = build_comparison(spec, facts)
    except (ValueError, InvalidOperation, OSError) as exc:
        return dict(answer=f"Unable to verify the group figures. {exc}",
                    route="unsupported", engine="sqlite", records=[])
    for r in data["records"]:
        doc = docs.get(r["filename"], {})
        title = doc.get("title") or doc.get("original_filename") or r["filename"]
        data["answer"] += f"\n\n**{r['company']}** — {title}, page {r['page']}."
    if warnings:
        data["answer"] += "\n\n" + "\n".join(str(w) for w in warnings)
    return data
