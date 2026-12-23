"""Keep ambiguous aggregate ore questions out of numerical summation."""

import re
from src.query_router import normalise_query
from src.conversation_memory import resolve_query

ALL = {"all of them", "all three", "all companies", "all of the companies", "all"}


def combined(q):
    return (
        re.search(r"\bore\b", q)
        and not re.search(r"\b(iron|copper|nickel|gold|q[1-4]|quarter|half|growth)\b", q)
        and not any(x not in ("2025","fy25","fy2025") for x in re.findall(r"\b(?:fy\d+|20\d\d)\b",q))
        and ("mined" not in q.split() or "combined" in q.split() or "weight" in q.split())
        and re.search(r"\b(total|combined|weight|overall|all ores)\b", q)
        and re.search(r"\b(produce[ds]?|production|output|mined)\b", q)
        and not re.search(r"\b(shipments?|processed|guidance|why|cost|sales)\b", q)
    )


def resolve(text, history, docs):
    from src.location_lookup import repair, location_request
    text = repair(text)
    q = normalise_query(text)
    last = history[-1] if history and history[-1].get("role") == "assistant" else {}
    prev = last.get("resolved_query", "")
    old = normalise_query(prev)
    companies = sorted({d["company"] for d in docs.values()})
    from src.company_search import company_names

    named = company_names(text, docs)
    single = next(
        (
            n
            for n in named
            if q
            in {normalise_query(n), "fmg" if n == "Fortescue" else normalise_query(n)}
        ),
        None,
    )
    if single and location_request(prev) and company_names(prev,docs)==[single]:
        return repair(prev)
    if combined(old):
        if q in ALL:
            return "Compare combined ore production by weight across all companies"
        if single:
            return f"{single} combined ore production by weight"
    if (
        q in ALL
        and last.get("content", "").startswith("Which company should I search?")
        and prev
    ):
        if re.search(r"\b(shipments?|ship|shipped)\b", old) and not company_names(
            prev, docs
        ):
            return (
                "Compare "
                + " and ".join(companies)
                + " iron ore shipments"
                + (" Q4" if "q4" in old.split() else "")
                + " in 2025"
                if re.fullmatch(
                    r"(?:compare |what were the )?(?:iron ore )?(?:q4 )?shipments(?: in (?:fy25|2025))?",
                    old,
                )
                else text
            )
    if (
        single
        and prev
        and last.get("content", "").startswith("Which company should I search?")
        and not company_names(prev, docs)
    ):
        return single + " " + prev
    return resolve_query(text, history)


def explain(names, docs, metadata):
    from src.analytics_data import load_facts, observations, fmt
    import sqlite3

    scope = names or sorted({d["company"] for d in docs.values()})
    lines = [
        "**No comparable combined ore total is available in the production snapshot.** "
        "Ore mined, processed material and finished products measure different stages. Adding them can count the same material twice."
    ]
    try:
        facts, _ = load_facts(metadata=metadata)
    except (OSError, ValueError, sqlite3.Error):
        return "Rebuild the production snapshot with `python -m src.production_store`."
    lines += [
        "",
        "Here are individual 2025 iron ore figures for context. They cannot establish an overall ranking.",
        "",
        "| Company | Scope | Measure | Volume | Period end | Source |",
        "|---|---|---|---:|---|---|",
    ]
    rows = observations(facts, "Annual production", "Mt") + observations(
        facts, "Annual ore mined", "Mt"
    )
    for company in scope:
        candidates = [
            r
            for r in rows
            if r["company"] == company
            and r["product"] == "Iron ore"
            and (
                r["operation"] == "Group"
                or (
                    company == "Rio Tinto"
                    and r["operation"] == "Pilbara"
                    and r["basis"] == "100%"
                )
            )
        ]
        if len(candidates) != 1:
            lines.append(f"| {company} | — | No unique figure | — | — | — |")
            continue
        r = candidates[0]
        mass = " wet" if company == "Fortescue" else ""
        lines.append(
            f"| {company} | {r['operation']} · {r['basis']} | {r['metric']} | {fmt(r['value'])} Mt{mass} | {r['ending']} | {r['source']} |"
        )
    return "\n".join(lines)
