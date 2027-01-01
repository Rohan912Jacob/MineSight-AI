"""Explicit catalogue commands for chat. Ordinary questions keep their original route."""
import sqlite3
from time import perf_counter

from src.catalogue_executor import run_question
from src.catalogue_math import calculate_question
from src.catalogue_retrieval import EvidenceIndex, Scope
from src.data_catalogue import load_catalogue


def render(result, docs):
    lines = []
    if "formula" in result:
        lines.append(f"**{result['operator'].replace('_', ' ').title()}** "
                     f"{result['formula']} = **{result['value']} {result['unit']}** "
                     f"(inputs in {result['input_unit']})")
    for row in result["records"]:
        scope = " · ".join(row[k] for k in
                           ("company", "product", "operation", "metric", "period", "basis"))
        amount = row["value"]
        if row["high"] is not None:
            amount += "–" + row["high"]
        title = docs[row["filename"]].get("title") or row["filename"]
        pages = ", ".join(f"p. {s['page']}" for s in row["sources"])
        lines.append(f"{scope} — **{amount} {row['display_unit']}**  \n{title}, {pages}")
    return "\n\n".join(lines + result.get("warnings", []))


def command(query, metadata, docs, company_names, *, generate=None):
    parts = query.strip().split(maxsplit=1)
    if not parts or parts[0].lower() not in {"/lookup", "/calc", "/sources"}:
        return None
    start = perf_counter()
    mode = parts[0].lower()
    usage = {}

    def reply(answer, route="clarification", **extra):
        elapsed = perf_counter() - start
        generation = usage.get("response_time") or 0
        return dict(question=query, answer=answer, sources=extra.pop("sources", []),
                    engine="catalogue", route=route, finish_reason="catalogue",
                    input_tokens=usage.get("input_tokens") or 0,
                    output_tokens=usage.get("output_tokens") or 0,
                    tokens_per_second=usage.get("tokens_per_second") or 0,
                    generation_time=generation, retrieval_time=max(0, elapsed-generation),
                    total_time=elapsed, **extra)

    if len(parts) < 2:
        return reply(f"Add a company and a question after {mode}.")
    question = parts[1]
    names = list(dict.fromkeys(company_names(question, docs)))
    if not names:
        return reply("Name the company or companies to search.")
    if set(names) - {d["company"] for d in docs.values()}:
        return reply("A requested company has no indexed report.", "unsupported")

    if mode == "/sources":
        found = EvidenceIndex(metadata, docs).search(question, [Scope(n) for n in names])
        lines = ["Candidate passages ranked by keyword overlap. Verify relevance in the excerpts."]
        for name, ids in zip(names, found["citation_ids"]):
            refs = [f"[{i}] p. {found['sources'][i-1]['page_number']}" for i in ids]
            lines.append(name + " — " + (", ".join(refs) or "No matching passage."))
        return reply("\n\n".join(lines), "catalogue_sources", sources=found["sources"],
                     catalogue_status=found["status"])

    try:
        catalogue = load_catalogue(metadata=metadata, reports=docs)
    except (ValueError, OSError, sqlite3.Error, RuntimeError):
        return reply("Cannot verify the production snapshot. Check the index and rebuild "
                     "with `python -m src.production_store` if stale.", "unsupported")

    def interpret(**kwargs):
        backend = generate
        if backend is None:
            from src.llm import generate_response
            backend = generate_response
        output = backend(**kwargs)
        usage.update(output)
        return output

    run = calculate_question if mode == "/calc" else run_question
    try:
        result = run(question, catalogue, generate=interpret)
    except (ValueError, KeyError, TypeError, ArithmeticError):
        return reply("Could not validate the interpretation. Specify scope, metric and period.")
    except (OSError, RuntimeError):
        return reply("Local interpretation unavailable. Check Ollama.", "unsupported")
    status = result["status"]
    if status == "clarification":
        for issue in result["issues"]:
            if issue.startswith("Specify reporting basis for target "):
                return reply(issue, catalogue_status=status)
    if status != "success":
        return reply("No verified result. Specify the company, operation, basis, metric "
                     "and period, or retry without the command.", catalogue_status=status)
    rows = result["records"]
    if ({r["company"] for r in rows} != set(names) or
            any(docs.get(r["filename"], {}).get("company") != r["company"] for r in rows)):
        return reply("The matched reports do not cover the requested companies exactly.")
    route = "calculation" if mode == "/calc" else "catalogue_lookup"
    return reply(render(result, docs), route, catalogue_status=status, catalogue_records=rows)
