import re
from pathlib import Path
import pymupdf

COMPANY_ALIASES = {
    "BHP": ["bhp", "bhp group"],
    "Rio Tinto": ["rio tinto", "riotinto"],
    "Fortescue": ["fortescue", "fmg"],
    "Woodside": ["woodside", "woodside energy"]
}

COMMODITY_ALIASES = {
    "Copper": ["copper"],
    "Iron ore": ["iron ore", "ironore"],
    "Steelmaking coal": [
        "steelmaking coal",
        "metallurgical coal",
        "coking coal"
    ],
    "Energy coal": [
        "energy coal",
        "thermal coal"
    ],
    "Nickel": ["nickel"],
    "Potash": ["potash"],
    "Gold": ["gold"],
    "Lithium": ["lithium"],
    "Zinc": ["zinc"],
    "Silver": ["silver"],
    "Uranium": ["uranium"]
}

REPORT_METADATA = {
    "bhp_2025.pdf": {
        "company": "BHP",
        "title": "FY2025 Operational Review",
        "year": 2025
    }
}


def normalise_query(query):
    """Normalise user input for intent detection."""

    query = query.lower().strip()

    query = re.sub(r"['’]s\b", "", query)

    query = re.sub(r"[^\w\s]", " ", query)

    query = re.sub(r"\s+", " ", query)

    return query.strip()


def identify_company(query):
    """Identify a company from its known aliases."""

    query = normalise_query(query)

    for company, aliases in COMPANY_ALIASES.items():

        for alias in aliases:

            pattern = rf"\b{re.escape(alias)}\b"

            if re.search(pattern, query):
                return company

    return None

def identify_commodities(query):
    """Identify all recognised commodities in a question."""

    query = normalise_query(query)

    identified = []

    for commodity, aliases in COMMODITY_ALIASES.items():

        for alias in aliases:

            pattern = rf"\b{re.escape(alias)}\b"

            if re.search(pattern, query):
                identified.append(commodity)
                break

    return identified

def identify_query_type(query):
    """Classify a user question for downstream processing."""

    query = normalise_query(query)

    company = identify_company(query)
    commodities = identify_commodities(query)

    document_terms = (
        r"\b(reports?|documents?|files?|pdfs?|"
        r"companies|knowledge base|datasets?|library)\b"
    )

    availability_terms = (
        r"\b(have|has|possess|posses|available|"
        r"indexed|uploaded|stored|contain|contains|"
        r"accessible|access|list|show|library|"
        r"provide|include|includes|cover)\b"
    )

    research_terms = (
        r"\b(production|produce|produced|revenue|"
        r"profit|expenditure|spending|capex|"
        r"guidance|growth|increase|decrease|"
        r"costs?|performance|output|sales|"
        r"ebitda|capacity|completion|progress|"
        r"forecast|estimates?|investment|"
        r"why|explain|reasons?|risks?)\b"
    )

    comparison_terms = (
        r"\b(compare|comparison|versus|vs|"
        r"difference|both|common|same)\b"
    )

    has_document_term = bool(
        re.search(document_terms, query)
    )

    has_availability_term = bool(
        re.search(availability_terms, query)
    )

    has_research_term = bool(
        re.search(research_terms, query)
    )

    has_comparison_term = bool(
        re.search(comparison_terms, query)
    )

        # Document page count
    page_count_terms = (
        r"\b(how many pages|number of pages|"
        r"total pages|page count|page length|"
        r"how long is the report)\b"
    )

    if re.search(page_count_terms, query):
        return "document_page_count"
    
    # 1. Multiple commodities in a comparison
    if len(commodities) >= 2 and has_comparison_term:
        return "cross_commodity"

    # 2. Preserve analytical and research questions
    if has_research_term or has_comparison_term:
        return "rag"

    # 3. Company report availability
    if company and not commodities:

        if has_availability_term or has_document_term:
            return "company_availability"

    # 4. Commodity information availability
    if commodities and has_availability_term:
        return "commodity_availability"

    # 5. General document inventory
    if has_document_term and (
        has_availability_term
        or query.startswith(("what", "which", "how many"))
    ):
        return "document_inventory"

    # 6. Everything else goes to RAG
    return "rag"


def get_document_inventory(metadata):
    """Return all indexed reports."""

    documents = sorted({
        record["filename"]
        for record in metadata
    })

    if not documents:
        return "There are currently no indexed reports."

    response = [
        "### Available reports",
        "",
        f"**Total indexed reports:** {len(documents)}",
        ""
    ]

    for filename in documents:

        info = REPORT_METADATA.get(filename)

        if info:

            response.append(
                f"- **{info['company']} — {info['title']}** "
                f"(`{filename}`)"
            )

        else:
            response.append(f"- `{filename}`")

    response.append("")

    response.append(
        f"Total searchable records: **{len(metadata)}**"
    )

    return "\n".join(response)


def get_company_availability(query, metadata):
    """Check whether a requested company's report exists."""

    company = identify_company(query)

    documents = sorted({
        record["filename"]
        for record in metadata
    })

    matching_reports = []

    for filename in documents:

        info = REPORT_METADATA.get(filename)

        if info and info["company"] == company:
            matching_reports.append(info["title"])

    if matching_reports:

        report_list = "\n".join(
            f"- {title}" for title in matching_reports
        )

        return (
            f"Yes, I have the following **{company}** "
            f"reports indexed:\n\n{report_list}"
        )

    return (
        f"I currently don't have a **{company}** "
        f"report registered in the knowledge base.\n\n"
        f"{get_document_inventory(metadata)}"
    )

def get_document_page_count(query, metadata):
    """Retrieve the actual page count of indexed PDFs."""

    company = identify_company(query)

    documents = sorted({
        record["filename"]
        for record in metadata
    })

    if company:

        documents = [
            filename
            for filename in documents
            if REPORT_METADATA.get(
                filename, {}
            ).get("company") == company
        ]

    if not documents:

        if company:
            return get_company_availability(
                query,
                metadata
            )

        return "There are currently no indexed reports."

    response = [
        "### Report page count",
        ""
    ]

    raw_folder = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "raw"
    )

    for filename in documents:

        pdf_path = raw_folder / Path(filename).name

        info = REPORT_METADATA.get(filename, {})

        title = info.get("title", filename)
        company_name = info.get("company", "")

        if company_name:
            title = f"{company_name} — {title}"

        try:

            with pymupdf.open(pdf_path) as document:
                page_count = document.page_count

            response.append(
                f"- **{title}** — "
                f"**{page_count} pages**"
            )

        except (RuntimeError, OSError, ValueError):

            response.append(
                f"- **{title}** — Page count unavailable"
            )

    return "\n".join(response)

if __name__ == "__main__":

    test_queries = [
        "What company reports do you have?",
        "Do you have the Rio Tinto?",
        "Do you have RioTinto's report?",
        "Do you have BHP?",
        "Is Fortescue available?",
        "What documents are indexed?",
        "Do you have information on iron ore?",
        "Do you have information about copper?",
        "Do you have lithium data?",
        "Compare iron ore and copper per mine that does both.",
        "Compare copper and nickel production.",
        "Compare copper production at Escondida and Antamina.",
        "How much copper did BHP produce in FY25?",
        "How much is BHP spending on Jansen Stage 1?",
        "What is BHP's copper production guidance for FY26?",
        "Why did nickel production decrease?",
        "What is the capital of France?"
    ]

    for query in test_queries:

        print("=" * 70)
        print(f"Question: {query}")
        print(f"Intent: {identify_query_type(query)}")
        print(f"Company: {identify_company(query)}")
        print(f"Commodities: {identify_commodities(query)}")
        print()