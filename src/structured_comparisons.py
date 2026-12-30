"""Read-only production and guidance comparisons for MineSight 8.17."""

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


# A pair is (company, product, operation, ownership basis, metric).
# Keep these scopes explicit: neither product totals nor shares are additive.
_COAL = (("BHP", "Energy coal", "NSWEC", "reported", "production"),
         ("BHP", "Steelmaking coal", "BMA", "reported", "production"))
_PILBARA = tuple(("Rio Tinto", "Iron ore", "Pilbara", "100%", m)
                 for m in ("production", "shipments"))
_VOLUME_WORDS = set("""
please show give me compare comparison volumes volume figures figure both the of
in for on at between and versus vs with how much was were what which did is are
a by side group annual full year quarter q4 basis more less larger higher
lower greater smaller bigger difference gap than or mt kt 2025 fy25 fy2025
""".split())


def pair_spec(question):
    """Accept explicit annual or Q4 requests with exactly two compatible measures."""
    q = question.casefold().replace("’", "'")
    q = re.sub(r"\b(bhp|tinto|riotinto|fortescue|fmg)'s\b", r"\1", q)
    q = re.sub(r"\brio\s+tinto\b", "riotinto", q)
    q = re.sub(r"\b(?:fourth|last|final) quarter\b", "q4", q)
    q = re.sub(r"\b(?:million tonnes|megatonnes?)\b", "mt", q)
    q = re.sub(r"\b(?:thousand tonnes|kilotonnes?)\b", "kt", q)
    q = re.sub(r"\b100\s*(?:%|per\s*cent\b)", " fullbasis ", q)
    if re.search(r"[^a-z0-9\s.,?!-]", q):
        return None
    words = set(re.findall(r"[a-z0-9]+", q))
    if not words & {"compare", "comparison", "both", "vs", "versus", "side",
                    "larger", "more", "less", "higher", "lower", "greater",
                    "smaller", "bigger", "difference", "gap", "show", "give"}:
        return None
    if ("quarter" in words and "q4" not in words) or ("basis" in words and not words & {"group", "reported", "fullbasis"}):
        return None
    if len(words & {"2025", "fy25", "fy2025"}) != 1 or {"kt", "mt"} <= words:
        return None
    quarter = "q4" in words
    if quarter and words & {"annual", "full", "year"}:
        return None
    if {"bhp", "energy", "steelmaking", "coal"} <= words:
        allowed = {"bhp", "energy", "steelmaking", "coal", "reported", "production", "output"}
        pair = _COAL
    elif {"riotinto", "pilbara"} <= words:
        if not (words & {"production", "produced", "output"} and
                words & {"shipments", "shipment", "shipped"}) or words & {"fy25", "fy2025", "group"}:
            return None
        allowed = {"riotinto", "pilbara", "operations", "iron", "ore", "production", "produced",
                   "output", "shipment", "shipments", "shipped", "fullbasis"}
        pair = _PILBARA
    elif words & {"fmg", "fortescue"}:
        metrics = [m for m, terms in (
            ("ore mined", {"mined", "mining"}), ("ore processed", {"processed", "processing"}),
            ("shipments", {"shipment", "shipments", "shipped"})) if words & terms]
        if len(metrics) != 2:
            return None
        allowed = {"fortescue", "fmg", "iron", "ore", "mined", "mining", "processed",
                   "processing", "shipments", "shipment", "shipped", "fullbasis"}
        pair = tuple(("Fortescue", "Iron ore", "Group", "100%", m) for m in metrics)
    else:
        return None
    if words - _VOLUME_WORDS - allowed:
        return None
    return pair, "Q4" if quarter else "Annual", "kt" if "kt" in words else "Mt"


def build_pair(spec, facts):
    pair, window, unit = spec
    selected = []
    for company, product, operation, basis, metric in pair:
        matching = [r for r in facts if (r["company"], r["product"], r["operation"],
                    r["basis"], r["metric"]) == (company, product, operation, basis, metric)]
        rows = observations(matching, f"{window} {metric}", unit)
        if len(rows) != 1:
            reason = "missing" if not rows else "ambiguous"
            return dict(answer=f"The {window.lower()} {product.lower()} {metric} record "
                        f"for {operation} ({basis}) is {reason}. I can't verify the comparison.",
                        engine="sqlite", route="unsupported", records=[])
        row = rows[0]
        if not row["value"].is_finite() or row["value"] < 0:
            raise ValueError("Invalid volume")
        selected.append(row)
    a, b = selected
    if any(a[k] != b[k] for k in ("company", "filename", "basis", "period", "ending", "display_unit")):
        raise ValueError("Incompatible reports or reporting periods")
    labels = [r["product"] if a["product"] != b["product"] else r["metric"].capitalize()
              for r in selected]
    gap = a["value"] - b["value"]
    winner = labels[0 if gap > 0 else 1]
    lines = [f"### {a['company']} · {a['product'] if a['product'] == b['product'] else 'Coal production'} · {a['period']} · {a['basis']}",
             f"Period ending {a['ending']}.",
             "", "| Measure | Operation | Volume | Source |", "|---|---|---:|---|"]
    for label, row in zip(labels, selected):
        lines.append(f"| {label} | {row['operation']} | {fmt(row['value'])} {unit} | {row['source']} |")
    lines += ["", f"**{winner}** exceeded **{labels[1 if gap > 0 else 0]}** by **{fmt(abs(gap))} {unit}**."
              if gap else "Both reported volumes were equal."]
    if a["company"] == "Fortescue":
        lines += ["Volumes are in wet metric tonnes."]
    if a["metric"] != b["metric"]:
        lines += ["These measures describe different stages. Their difference alone does not establish losses or inventory changes."]
    # The standard chart expects one metric and one commodity.
    return dict(answer="\n".join(lines), comparison_rows=selected, records=[],
                unit=unit, engine="sqlite", route="structured_analytics", intent="comparison")


def endpoint_spec(question):
    """Preserve the existing full-range comparison when no endpoint was requested."""
    q = re.sub(r"\byear[- ]ends?\b", "yearend", question.casefold())
    ends = set(re.findall(r"\b(upper|lower|top|bottom) (?:ends?|bounds?|limits?)\b", q))
    if len(ends) != 1:
        return None
    end = ends.pop()
    q = re.sub(r"\b(?:upper|lower|top|bottom) (?:ends?|bounds?|limits?)\b", "", q)
    q = re.sub(r"\b(?:include|yearend|each|their|reporting|dates?)\b", "", q)
    base = comparison_spec(q)
    if base and base[1] == "guidance":
        return base, "upper" if end in {"upper", "top"} else "lower"
    return None


def structured_comparison(question, metadata, docs):
    pair = pair_spec(question)
    endpoint = endpoint_spec(question)
    spec = endpoint[0] if endpoint else comparison_spec(question)
    if not spec and not pair:
        return None
    required = {pair[0][0][0]} if pair else BASES
    for company in required:
        if not any(d["company"] == company and str(d.get("financial_year")) == "2025"
                   for d in docs.values()):
            return None
    try:
        facts, warnings = load_facts(metadata=metadata)
        data = build_pair(pair, facts) if pair else build_comparison(spec, facts)
        if endpoint and not data["missing_companies"]:
            key = "high" if endpoint[1] == "upper" else "value"
            values = " and ".join(f"{r['company']} **{fmt(r[key])} {spec[2]}**"
                                  for r in data["records"])
            data["answer"] += f"\n\nThe {endpoint[1]} bounds are {values}."
    except (ValueError, InvalidOperation, OSError) as exc:
        return dict(answer=f"Unable to verify the group figures. {exc}",
                    route="unsupported", engine="sqlite", records=[])
    seen = set()
    for r in data.get("comparison_rows", data["records"]):
        ref = (r["filename"], r["page"])
        if ref in seen:
            continue
        seen.add(ref)
        doc = docs.get(r["filename"], {})
        title = doc.get("title") or doc.get("original_filename") or r["filename"]
        data["answer"] += f"\n\n**{r['company']}** — {title}, page {r['page']}."
    if warnings:
        data["answer"] += "\n\n" + "\n".join(str(w) for w in warnings)
    return data
