import re


def identify_query_type(query):
    """Determine how a user question should be processed."""

    query = re.sub(r"[?.!]+$", "", query.lower().strip())

    document_patterns = [
        "what company reports do you have",
        "what reports do you have",
        "what documents do you have",
        "which reports are available",
        "what reports are available",
        "list available reports",
        "show available reports",
        "list all documents",
        "what files do you have",
        "which companies are available",
        "what companies do you have",
        "how many documents are available",
        "how many reports do you have",
        "what is in your knowledge base"
    ]

    if query in document_patterns:
        return "document_inventory"

    return "rag"

def get_document_inventory(metadata):
    """Generate an answer from indexed document metadata."""

    documents = sorted({
        record["filename"]
        for record in metadata
    })

    if not documents:
        return "There are currently no indexed reports."

    report_names = {
        "bhp_2025.pdf": "BHP — FY2025 Operational Review"
    }

    response = [
        "### Available reports",
        "",
        f"**Total indexed reports:** {len(documents)}",
        ""
    ]

    for document in documents:

        report_name = report_names.get(
            document,
            document
        )

        response.append(
            f"- **{report_name}** — `{document}`"
        )

    response.append("")
    response.append(
        f"Total searchable records: **{len(metadata)}**"
    )

    return "\n".join(response)