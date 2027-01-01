"""MineSight's combined-index assistant. Keep the original BHP pipeline intact."""
import re
from time import perf_counter
from src.company_rankings import company_ranking
import pymupdf
import logging

from src.intelligent_router import intelligent_route
from src.evidence_grounding import grounded_response
from src.commodity_lookup import direct_lookup, production_table
from src.conversational_analytics import generate_analytics_response
from src.document_manager import DATA, list_reports, report_path
from src.index_manager import load_combined_index
from src.evidence_search import search as multi_query_search
from src.answer_checks import checked_generate
from src.prompt_builder import build_prompt, SYSTEM_PROMPT
from src.query_router import COMPANY_ALIASES, identify_query_type, normalise_query
from src.query_decomposer import identify_entities
from src.production_lookup import lookup
from src.production_queries import answer as sql_answer
from src.structured_comparisons import structured_comparison
from src.coverage_guard import coverage_message
from src.volume_scope import volume_scope
from src.calculation_router import (
    overlapping_bases, guidance_comparison,
    identify_calculation,
    handle_calculation
)

from src.analytics_data import load_facts
from src.derived_metrics import derived_response
from src.metric_followups import contextual_lookup, lookup_form

from src.location_lookup import (
    repair,
    location_answer,
    location_request
)
logger = logging.getLogger(__name__)
ROUTER_VERSION = "10.7"
BHP = "bhp_2025.pdf"
RIO = "Rio Tinto"


def catalogue(rows):
    uploads = {r["filename"]: r for r in list_reports()}
    docs = {}
    for row in rows:
        key = row["filename"]
        if key in docs:
            continue
        if key == BHP:
            docs[key] = dict(company="BHP", title="FY2025 Operational Review",
                             original_filename=BHP, financial_year=2025, filename=BHP)
        else:
            doc = dict(uploads[key])
            for company, aliases in COMPANY_ALIASES.items():
                if normalise_query(doc["company"]) in aliases:
                    doc["company"] = company
            docs[key] = doc
    return docs


def label(doc):
    return f"{doc['company']} · {doc['title']} ({doc['original_filename']})"


def page_count(doc):
    if "page_count" in doc:
        return doc["page_count"]
    with pymupdf.open(DATA / "raw" / BHP) as pdf:
        return pdf.page_count


def company_names(question, docs):
    question=repair(question)
    q = normalise_query(question.replace("’", "'"))
    aliases = dict(COMPANY_ALIASES)
    for doc in docs.values():
        aliases.setdefault(doc["company"], [normalise_query(doc["company"])])
    return [name for name, words in aliases.items()
            if any(re.search(rf"\b{re.escape(word)}\b", q) for word in words)]


def report_intent(question):
    return identify_query_type(re.sub(r"\bpage counts\b", "page count", question, flags=re.I))


def scope(question, docs):
    names = company_names(question, docs)
    available = sorted({d["company"] for d in docs.values()})
    missing = [n for n in names if n not in available]
    if missing:
        return [], f"No indexed report for {', '.join(missing)}. Available: {', '.join(available)}."
    if names:
        return names, None
    if report_intent(question) in {"document_inventory", "document_page_count"}:
        return available, None
    q = normalise_query(question)
    if re.search(r"\b(pilbara|oyu tolgoi|simandou)\b", q) and RIO in available:
        return [RIO], None
    if identify_entities(question) and "BHP" in available:
        return ["BHP"], None
    if len(available) == 1:
        return available, None
    return [], "Which company should I search? Please include " + " or ".join(available) + " in your question."


def retrieve(question, model, vectors, rows, docs, names, top_k=5):
    """Filter before ranking. Restore global indices after each independent search."""
    groups = []
    for company in names:
        ids = [i for i, r in enumerate(rows) if docs[r["filename"]]["company"] == company]
        if not ids:
            raise ValueError(f"No records for {company}")
        local = [rows[i] for i in ids]
        hits = multi_query_search(question, model, vectors[ids], local,
                                  top_k=top_k, results_per_query=2)
        group = []
        for hit in hits:
            i = ids[hit["index"]]
            doc = docs[rows[i]["filename"]]
            group.append(dict(hit, index=i, company=company, filename=label(doc)))
        groups.append(group)
    # Alternate companies so a single company cannot monopolise the context.
    hits = [group[i] for i in range(top_k) for group in groups if i < len(group)]
    hits = hits[:max(top_k, len(groups))]
    for rank, hit in enumerate(hits, 1):
        hit["rank"] = rank
    return hits


def rio_summary(doc):
    """Only parse the verified Q4 2025 page layout. Never use a fixed answer."""
    if doc["company"] != RIO or doc["financial_year"] != 2025:
        return {}
    with pymupdf.open(report_path(doc)) as pdf:
        text = " ".join(pdf[0].get_text().split())
    if ("Rio Tinto releases fourth quarter 2025 production results" not in text
            or "Q4 2025 vs Q4 2024 2025 vs 2024 2025 guidance" not in text):
        return {}
    result = {}
    for name, heading, unit in [
        ("copper", "Copper (consolidated basis)", "kt"),
        ("production", "Pilbara iron ore production (100% basis)", "Mt"),
        ("shipments", "Pilbara iron ore shipments (100% basis)", "Mt"),
    ]:
        pattern = (re.escape(heading + " " + unit) +
                   r" [\d,.]+ [+-]?\d+ % ([\d,.]+) ([+−-]?\d+|—) %")
        matches = re.findall(pattern, text)
        if len(matches) == 1:
            amount, change = matches[0]
            result[name] = (amount + " " + unit, change + "%")
    return result


def exact_answer(question, names, rows, docs):
    """Narrow annual queries only. Other questions use scoped text search."""
    q = normalise_query(question.replace("’", "'"))
    q = re.sub(r"\bfy\s*(?:20)?25\b", "2025", q)
    if RIO not in names or not set(names) <= {"BHP", RIO}:
        return None
    candidates = [d for d in docs.values() if d["company"] == RIO and d["financial_year"] == 2025]
    if len(candidates) != 1:
        return None
    rio = candidates[0]
    q = re.sub(r"\b(rio tinto|riotinto|bhp group|bhp|and|vs|versus|between|the)\b", " ", q)
    q = " ".join(q.split())
    q = re.sub(r" (in |for )?2025$", "", q)
    copper = re.fullmatch(r"(?:compare |what was |what is )?copper production|how much copper did produce", q)
    growth = re.fullmatch(r"(?:what was )?copper production growth|how much did copper production grow", q)
    pilbara = re.fullmatch(r"(?:what was |what were )?pilbara iron ore (production|shipments)(?: on (?:a )?100 basis)?", q)
    if not (copper or growth or pilbara):
        return None
    values = rio_summary(rio)
    cite = f"Source: {label(rio)}, page 1."
    if len(names) == 1:
        if pilbara and pilbara[1] in values:
            amount = values[pilbara[1]][0]
            return f"Rio Tinto reported **{amount}** of Pilbara iron ore {pilbara[1]} in 2025 (100% basis).\n\n{cite}"
        if (copper or growth) and "copper" in values:
            amount, change = values["copper"]
            return f"Rio Tinto reported **{amount}** of copper in 2025 (consolidated basis), **{change}** year on year.\n\n{cite}"
    elif copper and "copper" in values and BHP in docs:
        table = production_table(rows)
        if table.empty:
            return None
        total = table[(table.operation == "Copper") & (table.unit == "kt")]
        if len(total) == 1:
            amount = total.iloc[0].fy25_production
            return ("| Company | Reporting year ended | Copper production | Basis |\n"
                    "|---|---|---:|---|\n"
                    f"| BHP | 30 June 2025 | {amount:,.1f} kt | Group as reported [1] |\n"
                    f"| Rio Tinto | 31 December 2025 | {values['copper'][0]} | Consolidated [2] |\n\n"
                    "The reporting periods differ.\n\n"
                    f"[1] {label(docs[BHP])}, page 1.  \n[2] {label(rio)}, page 1.")
    return None


def report_overview(q, names, docs, rows):
    """Use a shared, verified annual metric for a broad comparison."""
    docs = {k:d for k,d in docs.items() if d["company"] in names}
    if set(names) != {"BHP", RIO} or len(docs) != 2 or BHP not in docs:
        return None
    words = re.sub(r"\b(bhp group|bhp|rio tinto|riotinto|and|vs|versus|the|of|from|"
                   r"between|two|both|for|their|these|2025|fy25|fy2025|please|can|you)\b", " ", q)
    if not re.fullmatch(r"(?:compare|comparison) (?:company )?reports?", " ".join(words.split())):
        return None
    rio = next(d for d in docs.values() if d["company"] == RIO)
    copper = rio_summary(rio).get("copper")
    table = production_table(rows)
    if not copper or table.empty:
        return "Which metric should I compare across the two reports?"
    total = table[(table.operation == "Copper") & (table.unit == "kt")]
    if len(total) != 1:
        return "I could not verify a unique BHP copper total."
    bhp = total.iloc[0]
    return (
        "### Report overview\n\nBoth reports include annual copper production. "
        "The Rio Tinto quarterly review also covers the full calendar year.\n\n"
        "| Report | Year ended | Copper | YoY | Basis |\n"
        "|---|---|---:|---:|---|\n"
        f"| BHP [1] | 30 June 2025 | {bhp.fy25_production:,.1f} kt | {bhp.yoy_change:+g}% | Group as reported |\n"
        f"| Rio Tinto [2] | 31 December 2025 | {copper[0]} | {copper[1]} | Consolidated |\n\n"
        "The periods end six months apart. Each growth rate uses that company's own prior year.\n\n"
        f"[1] {label(docs[BHP])}, page 1.  \n[2] {label(rio)}, page 1."
    )


def copper_drivers(q, names, selected):
    """Read the executive summary and Oyu Tolgoi section of this particular review."""
    if names != [RIO] or len(selected) != 1:
        return None
    if not (re.search(r"\bcopper\b", q)
            and re.search(r"\b(why|factors?|drivers?|caused|contributed|drove|explain|driven)\b", q)
            and re.search(r"\b(growth|grew|grow|rose|increas\w*|higher|rise)\b", q)):
        return None
    if re.search(r"\b(q[1-4]|quarter\w*|h[12]|guidance|forecast|prices?|costs?|sales|"
                 r"revenues?|kennecott|escondida|gold|equivalent|cueq|shipments?)\b", q):
        return None
    if any(y not in ("2025", "25") for y in re.findall(r"\b(?:fy\s*)?(\d{2,4})\b", q)):
        return None
    doc = selected[0]
    copper = rio_summary(doc).get("copper")
    if not copper:
        return None
    with pymupdf.open(report_path(doc)) as pdf:
        if pdf.page_count < 10:
            return None
        summary, detail = [" ".join(pdf[i].get_text().split()) for i in (0, 9)]
    driver = re.search(r"Copper: Annual production grew (\d+)% YoY[^.]*driven by the "
                       r"successful ramp-up of Oyu Tolgoi", summary)
    mine = re.search(r"Oyu Tolgoi • Q4:.*?YoY: rising contribution from higher grade "
                     r"underground material, supported by the now fully operational conveyor "
                     r"to surface, combined with higher grade from the open pit\. "
                     r"Full year copper production increased by (\d+)% YoY", detail)
    if not driver or not mine or copper[1] != "+" + driver[1] + "%":
        return None
    return (
        f"Rio Tinto attributed its **{driver[1]}% increase in consolidated copper production** "
        "in 2025 to the ramp-up at **Oyu Tolgoi** [1]. "
        "The mine processed more high-grade underground material as the conveyor to the "
        "surface became fully operational. Open-pit ore grades also improved. "
        f"Production at Oyu Tolgoi itself rose **{mine[1]}%** year on year [2].\n\n"
        f"{label(doc)} · [1] page 1 · [2] page 10."
    )

def try_intelligent_route(query, metadata, docs):
    """
    Attempt intelligent query planning and execution.

    Return None when the existing pipeline should
    continue processing the question.
    """

    try:

        result = intelligent_route(
            query,
            metadata,
            docs
        )

        if not result.get("handled"):
            return None

        answer = result.get("answer")

        if not isinstance(answer, str) or not answer.strip():
            return None

        plan = result.get("plan", {})

        return {
            "question": query,
            "answer": answer,
            "sources": [],
            "engine": "intelligent_router",
            "route": result["route"],
            "intent": plan.get("intent"),
            "query_plan": plan,
            "corrections": result.get("corrections", []),
            "records": result.get("records", []),
            "planning_time": result.get("planning_time", 0),
            "retrieval_time": max(
                0,
                result["total_time"]
                - result["planning_time"]
            ),
            "generation_time": result["planning_time"],
            "total_time": result["total_time"],
            "input_tokens": result.get("input_tokens", 0),
            "output_tokens": result.get("output_tokens", 0),
            "tokens_per_second": 0,
            "finish_reason": "metadata_lookup"
        }

    except Exception:

        logger.exception(
            "Intelligent routing failed. "
            "Continuing through the existing pipeline."
        )

        return None

def lookup_wording(query, names):
    """Translate unambiguous volume wording for the existing bounded readers."""
    if len(names) != 1:
        return None
    company = names[0]
    text = re.sub(r"\s+", " ", query.lower().replace("’", "'")).strip(" ?.").replace("'s ", " ")
    # Preserve the product, reporting column and requested unit for the SQL reader.
    if company == "Rio Tinto" and re.fullmatch(
        r"(?:in (?:mt|kt),? )?how (?:much|many) bauxite did rio tinto ship to third parties "
        r"in q4 2025(?: on its share basis)?(?: in (?:mt|kt))?", text
    ):
        units = re.findall(r"\b(?:mt|kt)\b", text)
        if len(units) <= 1:
            return "Rio Tinto bauxite third party shipments Q4 2025 share " + " ".join(units)
    if re.search(r"\b(?:why|explain|drivers?|caused|impact|growth|rank|difference|"
                 r"more|less|per|each|average|excluding|except|exclude|daily|monthly|"
                 r"percentage|contribution|share|combined|together|versus|compare|"
                 r"change|increase|decrease|cost|price|sales|forecast|projected)\b|%",
                 re.sub(r"\b100\s*%", "100 percent", text)):
        return None
    if len(re.findall(r"\b(?:fy\s*(?:20)?\d\d|20\d\d)\b", text)) != 1:
        return None
    original = text
    if company in {"Rio Tinto", "BHP"}:
        text = lookup_form(query, company)
    if company == "Rio Tinto":
        text = re.sub(r"\b(?:last|fourth|final) quarter (?:of )?(20\d\d)\b", r"q4 \1", text)
        text = re.sub(r"^express ", "give ", text)
        text = re.sub(r"\b(?:the )?(?:final|last) three months of (20\d\d)\b", r"q4 \1", text)
        text = re.sub(r"\bon (?:a )?b2o3 content basis\b", "b2o3 content", text)
    elif company in ("BHP", "Fortescue"):
        if "calendar" in text:
            return None
        text = re.sub(r"\b(?:june|last|fourth|final) quarter (?:of )?(fy(?:20)?\d\d)\b", r"q4 \1", text)
        text = re.sub(r"\b(?:twelve|12) months (?:to|ending|ended) (?:30 )?june (20\d\d)\b", r"fy\1", text)
        if company == "Fortescue":
            text = re.sub(r"\bore (?:went|passed) through (fortescue|fmg) processing\b",
                          r"ore did \1 process", text)
            text = re.sub(r"\bwhat tonnage of\b", "how much", text)
        else:
            text = re.sub(r"\b(?:the )?quarter end(?:ed|ing) 30 june 2025\b", "q4 fy25", text)
            text = re.sub(r"\bdid bhp report for q4 fy25\b", "did bhp produce in q4 fy25", text)
            text = re.sub(r"\bwestern australia nickel\b", "nickel", text)
            text = re.sub(r"\bnsw energy coal\b", "nswec energy coal", text)
            text = re.sub(r"\bguidance interval\b", "guidance range", text)
            text = re.sub(r"\bwhat did bhp report for\b", "what was bhp", text)
            if re.search(r"\b(?:kt|mt|kilotonnes?|million tonnes)\b", text):
                text = re.sub(r"\bcontribute(?:d)? to bhp\b", "produce for bhp", text)
    else:
        return None
    if text == original:
        return None
    text = re.sub(r"\b(?:during|over)\b", "in", text)
    text = re.sub(r"\b(?:in|for) the (q4|fy\d+)\b", r"in \1", text)
    text = re.sub(r"\b(kilotonnes?)\b", "kt", text)
    return text


def ask(query, model, embeddings, metadata, docs):
    query=repair(query)
    original_query = query
    start = perf_counter()

    def direct(answer):
        elapsed = perf_counter() - start
        return dict(question=original_query, answer=answer, sources=[], finish_reason="metadata_lookup",
                    retrieval_time=elapsed, total_time=elapsed, generation_time=0,
                    input_tokens=0, output_tokens=0, tokens_per_second=0)

    if query.lstrip().startswith("/"):
        from src.catalogue_pipeline import command
        result = command(query, metadata, docs, company_names)
        if result is not None:
            return result

    # Only exact guidance bounds and verified prior-year table columns.
    contextual = contextual_lookup(query, company_names(query, docs), metadata, docs, load_facts)
    if contextual is not None:
        return {**direct(contextual["answer"]), **contextual}

    coverage_issue = coverage_message(
        query,
        docs
    )

    if coverage_issue:

        return dict(
            direct(coverage_issue),
            engine="coverage_guard",
            route="unsupported"
        )

    scoped = volume_scope(query, company_names(query, docs), metadata, docs)
    if scoped is not None:
        return {**direct(scoped["answer"]), **scoped}

    if overlapping_bases(query):
        return dict(direct(
            "Adding reported and full-basis volumes for the same operation would "
            "double-count the reported share. Use one basis or compare them side by side."
        ), engine="coverage_guard", route="unsupported")

    derived = derived_response(query, company_names(query, docs), metadata, docs)
    if derived is not None:
        return {**direct(derived["answer"]), **derived}

    comparison_query = guidance_comparison(query)
    if comparison_query:
        value = lookup(comparison_query, company_names(query, docs), metadata, docs)
        if value:
            return dict(direct(value), engine="production_lookup", route="direct",
                        lookup_query=comparison_query)

    # Phase 8.12E — Evidence grounding

    grounded = grounded_response(
        query=query,
        docs=docs,
        metadata=metadata,
        model=model,
        embeddings=embeddings,
        names=company_names(query, docs),
        retrieve=retrieve,
        direct=direct
    )

    if grounded is not None:
        return grounded
    
        # Phase 8.12C — Structured company comparisons

    comparison = structured_comparison(
        query,
        metadata,
        docs
    )

    if comparison is not None:

        response = direct(
            comparison["answer"]
        )

        response.update(comparison)

        return response

        # Phase 8.12D — Deterministic company rankings

    ranking = company_ranking(
        query,
        metadata,
        docs
    )

    if ranking is not None:

        response = direct(
            ranking["answer"]
        )

        response.update(ranking)

        return response

    # app_multicompany resolves valid additions to a full comparison before ask().
    q = normalise_query(query.replace("’", "'"))
    if re.match(r"^(?:please )?(?:also )?(?:include|add)\b", q):
        return direct("Which operations should I compare, and for which commodity and year? "
                      "For example, ‘Compare copper production at Escondida, Antamina and Pampa Norte in FY25.’")
    from src.ore_scope import combined, explain, ALL
    if combined(q):
        requested = company_names(query, docs)
        if all(any(d["company"] == n for d in docs.values()) for n in requested):
            return direct(explain(requested, docs, metadata))
    if q in ALL:
        return direct("Which metric should I compare across the indexed companies? For example, ‘Compare iron ore shipments in 2025.’")
    if re.fullmatch(r"(?:compare |what were the )?(?:iron ore )?(?:q4 )?shipments(?: in (?:fy25|2025))?", q) and any(d["company"]=="Fortescue" for d in docs.values()):
        q = "compare " + " and ".join(sorted({d["company"].lower() for d in docs.values()})) + " " + q
        query=q
    # Distinguish absolute increases from growth rates

    growth_ranking = re.search(
        r"\b(greatest|largest|biggest|highest)\b",
        q
    )

    increase_request = re.search(
        r"\b(increase|improvement|gain)\b",
        q
    )

    percentage_request = re.search(
        r"\b(percentage|percent|rate|"
        r"yoy|year on year)\b",
        q
    ) or "%" in query

    absolute_request = re.search(
        r"\b(tonnes|tonnage|kt|mt|"
        r"absolute|kilotonnes)\b",
        q
    )

    if (
        growth_ranking
        and increase_request
        and re.search(
            r"\b(production|output)\b",
            q
        )
    ):

        if absolute_request:

            return direct(
                "An absolute production increase requires "
                "verified production volumes for both "
                "reporting periods. The current structured "
                "growth data contains percentage changes."
            )

        if not percentage_request:

            return dict(
                direct(
                    "Would you like to compare the percentage "
                    "growth in production or the absolute "
                    "increase in tonnes?"
                ),
                engine="clarification",
                route="clarification",
                clarification_type="growth_measure"
            )
    names, error = scope(query, docs)

    planner_attempted = False

    if error:

        # Preserve unsupported company safeguards
        if company_names(query, docs):
            return direct(error)

        # Detect cross-company analytical questions
        analytical_terms = re.search(
            r"\b(highest|lowest|largest|smallest|"
            r"biggest|greatest|fastest|slowest|"
            r"most|least|rank|ranking|"
            r"compare|comparison)\b",
            q
        )

        company_terms = re.search(
            r"\b(company|companies|producer|"
            r"producers|miners|miner)\b",
            q
        )

        if analytical_terms and company_terms:

            planner_attempted = True

            intelligent_result = try_intelligent_route(
                query,
                metadata,
                docs
            )

            if intelligent_result is not None:
                return intelligent_result

            # Permit document retrieval across companies
            # when the planner defers a research question.
            names = sorted({
                doc["company"]
                for doc in docs.values()
            })

        else:
            return direct(error)
    selected = [d for d in docs.values() if d["company"] in names]
    location = location_answer(query,selected)
    if location:
        return direct(location)
    if len(names)==1 and q in {normalise_query(names[0]), *COMPANY_ALIASES.get(names[0], [])}:
        return direct("### Indexed reports\n\n"+"\n".join("- "+label(d) for d in selected))
    focused = report_overview(q, names, docs, metadata) or copper_drivers(q, names, selected)
    if focused:
        return direct(focused)
    intent = report_intent(query)
    if intent in {"document_inventory", "company_availability", "document_page_count"}:
        items = []
        for d in selected:
            suffix = f" — **{page_count(d)} pages**" if intent == "document_page_count" else ""
            items.append("- " + label(d) + suffix)
        return direct("### Indexed reports\n\nTotal indexed reports: **" + str(len(selected)) + "**\n\n" + "\n".join(items))
    # Try a bounded numerical lookup before annual calculations.
    wording = lookup_wording(query, names) if query == original_query else None
    if wording and len(selected) == 1:
        if names == ["Fortescue"]:
            from src.fortescue import answer as fortescue_lookup
            value = fortescue_lookup(normalise_query(wording), names, metadata)
            if not (value or "").startswith("| Company"):
                value = None
        else:
            value = sql_answer(wording, names, metadata, docs)
        if value and re.search(r"\bq4\b", wording) and not re.search(r"\bq4\b", value, re.I):
            value = None
        if value:
            return dict(direct(value), engine="sqlite", lookup_query=wording)

        # Do not let an explicit fourth quarter degrade to annual data.
        if re.search(r"\bq4\b", wording) and not re.search(r"\bq4\b", q):
            query = wording
            q = normalise_query(query)

    # Phase 8.8 — Deterministic analytical calculations

    calculation = identify_calculation(query)

    if calculation and names == ["BHP"]:

        unsupported_terms = re.search(
            r"\b(grade|grades|reserves?|resources?|"
            r"recovery|recoveries|capacity|"
            r"emissions?|productivity|"
            r"profitability|efficiency|"
            r"forecast|guidance|quarterly|quarter|quarters|q[1-4]|"
            r"monthly|sales|exports?|"
            r"prices?|costs?|revenue)\b",
            q
        )

        if not unsupported_terms:

            try:

                facts, warnings = load_facts(
                    metadata=metadata
                )

                analytical_result = handle_calculation(
                    query,
                    facts
                )

                if analytical_result is not None:

                    answer = analytical_result["answer"]

                    if warnings:

                        answer += (
                            "\n\n**Data warnings**\n\n"
                            + "\n".join(
                                f"- {warning}"
                                for warning in warnings
                            )
                        )

                    response = direct(answer)

                    response["engine"] = "analytical_calculation"

                    response["calculation"] = analytical_result[
                        "calculation"
                    ]

                    response["records"] = analytical_result.get(
                        "records", []
                    )

                    response["commodity"] = analytical_result.get(
                        "commodity"
                    )

                    response["metric"] = analytical_result.get(
                        "metric"
                    )

                    response["period"] = analytical_result.get(
                        "period"
                    )

                    return response

            except (ValueError, OSError) as error:

                return direct(
                    "Unable to verify this calculation "
                    "against the production database.\n\n"
                    f"{error}"
                )
    # Existing FY25 chart comparisons keep their interactive response format.
    if names == ["BHP"] and len(selected)==1 and selected[0]["filename"] == BHP:
        chart = generate_analytics_response(query, [r for r in metadata if r["filename"] == BHP])
        if chart is not None:
            return chart
    if "Fortescue" in names:
        from src.fortescue import answer
        result = answer(q,names,metadata)
        if result:
            return dict(direct(result), engine="sqlite" if result.startswith("| Company") else "clarification")
    structured = sql_answer(query, names, metadata, docs)
    if structured:
        return dict(direct(structured), engine="sqlite")
    if names == ["BHP"] and len(selected) == 1 and selected[0]["filename"] == BHP:
        baseline = [r for r in metadata if r["filename"] == BHP]
        # An unqualified calendar year need not match BHP's June financial year.
        result = direct_lookup(query, baseline)
        if result is not None:
            return result
    exact = exact_answer(query, names, metadata, docs)
    if exact:
        return direct(exact)
    numeric = lookup(query, names, metadata, docs)
    if numeric:
        return dict(direct(numeric), engine="production_lookup", route="direct")

        # --------------------------------------------------
    # Phase 8.9B — Intelligent query planning
    # --------------------------------------------------

    research_question = re.search(
        r"^(why|what drove|what caused|"
        r"what factors|explain|describe|"
        r"where|what happened)\b",
        q
    )

    analytical_question = re.search(
        r"\b(production|producer|producers|"
        r"output|produce|produced|"
        r"shipments?|shipped|"
        r"processed|process|mined|"
        r"growth|increase|decrease|"
        r"highest|lowest|largest|"
        r"smallest|biggest|greatest|"
        r"ranking|rank|ore|tonnage)\b",
        q
    )

    if (
        not planner_attempted
        and analytical_question
        and not research_question
        and not location_request(query)
    ):

        intelligent_result = try_intelligent_route(
            query,
            metadata,
            docs
        )

        if intelligent_result is not None:
            return intelligent_result
        
    query = original_query if wording else query
    hits = retrieve(query, model, embeddings, metadata, docs, names)
    if not hits:
        return direct("No matching passages found.")
    elapsed = perf_counter() - start
    from src.llm import generate_response
    response = checked_generate(
        generate_response, build_prompt(query, hits), SYSTEM_PROMPT + """
Use the company on each source label. Cite evidence separately for each company.
BHP FY25 ended in June. Rio Tinto calendar 2025 ended in December.
For Pilbara distinguish shipments, production, 100% basis and attributable share.
If the period, units or basis cannot be established, say what is missing.""",
        hits, query)
    return dict(question=query, answer=response["answer"], sources=hits,
                validation=response["validation"],
                rejected_drafts=response.get("rejected_drafts", []),
                retrieval_time=elapsed, generation_time=response["response_time"],
                total_time=perf_counter()-start, **{k: response[k] for k in
                ("input_tokens", "output_tokens", "tokens_per_second", "finish_reason")})


if __name__ == "__main__":
    vectors, rows = load_combined_index()
    docs = catalogue(rows)
    print("Combined shape:", vectors.shape)
    for doc in docs.values():
        print(label(doc), page_count(doc), "pages")
    for q, wanted in [
        ("What was BHP's copper production in FY25?", "2,016.7 kt"),
        ("What was Rio Tinto's copper production in 2025?", "883 kt"),
        ("What was Pilbara iron ore production in 2025?", "327.3 Mt"),
        ("What were Pilbara iron ore shipments in 2025?", "326.2 Mt"),
        ("Compare BHP and Rio Tinto copper production in 2025.", "31 December 2025"),
        ("How many pages does Rio Tinto's report have?", "34 pages"),
        ("Do you have Fortescue?", "Fortescue ·" if any(d["company"]=="Fortescue" for d in docs.values()) else "No indexed report"),
    ]:
        answer = ask(q, None, vectors, rows, docs)["answer"]
        if wanted not in answer:
            raise AssertionError((q, answer))
        print("PASS", q)
    from src.conversation_memory import resolve_query

    def follow(old, new):
        return resolve_query(new, [{"role": "assistant", "resolved_query": old}])

    addition = "Include Pampa Norte as well."
    orphan = follow("What was Fortescue's iron ore production in 2025?", addition)
    checks = [
        (orphan, ["Which operations should I compare"]),
        ("What factors contributed to Rio Tinto's copper production growth?",
         ["Oyu Tolgoi", "11%", "61%", "page 10"]),
        ("compare the reports of bhp and riotinto",
         ["2,016.7 kt", "883 kt", "30 June", "31 December", "+8%", "+11%"]),
    ]
    for question, tokens in checks:
        answer = ask(question, None, vectors, rows, docs)["answer"]
        if not all(t in answer for t in tokens):
            raise AssertionError((question, answer))
        print("PASS", question)
    expanded = follow("Compare copper production at Escondida and Antamina in FY25.", addition)
    chart = ask(expanded, None, vectors, rows, docs)
    amounts = {r["operation"]: r["fy25_production"] for r in chart["data"]}
    if len(chart["data"]) != 3 or amounts != {"Escondida":1304.9, "Antamina":118.9, "Pampa Norte":267.6}:
        raise AssertionError(amounts)
    print("PASS valid three-operation follow-up")

    from src.embeddings import load_model
    model = load_model()
    for q, expected in [
        ("How much is BHP spending on Jansen Stage 1?", {"BHP"}),
        ("What milestone did Rio Tinto achieve at Simandou?", {RIO}),
        ("Compare BHP and Rio Tinto production growth.", {"BHP", RIO}),
    ]:
        names, error = scope(q, docs)
        hits = retrieve(q, model, vectors, rows, docs, names)
        if error or {docs[rows[h["index"]]["filename"]]["company"] for h in hits} != expected:
            raise AssertionError(q)
        print("PASS source filtering:", q)
        print([(h["company"], h["page_number"]) for h in hits])
