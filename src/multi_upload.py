"""Manage local text indexes and preview one report without changing chat retrieval."""
from datetime import date
from zipfile import BadZipFile

import streamlit as st

from src.document_manager import DATA, DuplicateReport, list_reports, register_pdf, report_path
from src.index_manager import _inputs, _read, index_report
from src.ingestion_pipeline import process_report
from src.semantic_search import semantic_search


def prepare_upload(report, model):
    """Also works for a registered upload whose first indexing attempt failed."""
    process_report(report, model)
    return index_report(report, model)


def read_upload(report):
    """Derive current state from verified files, since registration precedes indexing."""
    pdf = report_path(report)
    if not pdf.is_file():
        return "PDF missing", None, []
    if not pdf.with_name("chunks.json").is_file():
        return "Registered", None, []
    rows, digest, path = _inputs(report, DATA)
    if path.exists():
        vectors = _read(path, digest, rows)
        if vectors is not None:
            return "Indexed", vectors, rows
    return "Needs indexing", None, rows


def _process(report, model):
    try:
        with st.spinner("Extracting text, preparing chunks and indexing…"):
            result = prepare_upload(report, model)
        st.success(f"Report {result['status']} · {result['records']} text chunks")
    except Exception as error:
        st.error(f"PDF saved but processing failed. Retry below. {error}")


def _upload_form(model):
    with st.form("register_mining_report"):
        file = st.file_uploader("Mining report", type=["pdf"])
        left, right = st.columns([2, 1])
        company = left.text_input("Company", placeholder="Rio Tinto")
        year = right.number_input("Financial year ending", min_value=1000,
                                  max_value=9999, value=date.today().year, step=1)
        title = st.text_input("Report title", placeholder="Annual Report")
        submit = st.form_submit_button("Upload and index", type="primary")
    if not submit:
        return
    if file is None or not company.strip() or not title.strip():
        st.warning("Choose a PDF and enter the company and report title.")
        return
    try:
        with st.spinner("Checking PDF and looking for duplicates…"):
            report = register_pdf(file.getvalue(), file.name, company, title, year)
    except DuplicateReport as error:
        st.warning(str(error))
        return
    except (OSError, ValueError) as error:
        st.error(str(error))
        return
    _process(report, model)


def render_document_manager(model):
    st.header("Document Management")
    st.caption("Upload a text-based PDF and preview its search results below. "
               "Return to AI Assistant to search indexed reports. The dashboard covers BHP FY25.")
    _upload_form(model)
    st.divider()
    st.subheader("Uploaded reports")
    reports = list_reports()
    if not reports:
        st.info("No additional reports yet. The original BHP report is listed in the sidebar.")
        return

    catalog = {}
    table = []
    for report in reports:
        try:
            status, vectors, rows = read_upload(report)
        except (OSError, ValueError, KeyError, EOFError, BadZipFile) as error:
            st.error(f"Cannot read index for {report['original_filename']}: {error}")
            continue
        table.append({"Company": report["company"], "FY": report["financial_year"],
                      "Report": report["title"], "File": report["original_filename"],
                      "Text pages": f"{report['text_pages']}/{report['page_count']}",
                      "Chunks": len(rows), "Status": status})
        if vectors is not None:
            catalog[report["document_id"]] = report
        elif status != "PDF missing":
            if st.button(f"Retry indexing · {report['original_filename']}",
                         key="retry_" + report["document_id"]):
                _process(report, model)
                st.caption("Refresh the list to see the latest status.")
    if table:
        st.dataframe(table, hide_index=True, use_container_width=True)
    st.button("Refresh list", key="refresh_documents")
    if not catalog:
        return

    st.subheader("Search one uploaded report")
    def label(key):
        r = catalog[key]
        return f"{r['company']} · FY{r['financial_year']} · {r['title']} · {key[:8]}"
    key = st.selectbox("Report", list(catalog), format_func=label)
    with st.form("preview_" + key):
        question = st.text_input("Search for a topic or sentence")
        search = st.form_submit_button("Find passages")
    if search and question.strip():
        report = catalog[key]
        _, vectors, rows = read_upload(report)
        if vectors is None:
            st.warning("The index changed. Refresh the list.")
            return
        hits = semantic_search(question.strip(), model, vectors, rows, top_k=3)
        st.caption("Closest passages by similarity. Check the text for relevance.")
        for hit in hits:
            st.caption(f"Page {hit['page_number']} · Similarity {hit['score']:.3f}")
            st.text(hit["text"])
