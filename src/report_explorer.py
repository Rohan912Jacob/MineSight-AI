"""Read-only Streamlit view for local MineSight extraction reports."""
import csv
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "data/processed/evaluations/intake_1124"


def records(report):
    for section in ("primary", "recovery"):
        for item in report[section]:
            cell = item["original"]
            location = cell if section == "primary" else item
            link = cell.get("section_context") or cell.get("operation_link") or {}
            reasons = list(item["issues"])
            if section == "recovery" and item.get("hint") != "product":
                reasons.append("Product classification " + (item.get("hint") or "unavailable"))
            state = ("Excluded" if item.get("aggregate") else "Review" if reasons
                     else "Candidate" if section == "recovery" else "Screened")
            label = item.get("candidate_label") or cell.get("commodity") or cell["label"]
            if item.get("qualifier"):
                label += " (" + item["qualifier"] + ")"
            metric = item.get("proposed_metric") or item.get("metric") or "unknown"
            yield {
                "Product / label": label, "Metric": metric.replace("_", " ").capitalize(),
                "Period": cell["period"], "Value": cell["raw_value"], "Unit": cell.get("unit") or "—",
                "Page": location["page"], "Status": state,
                "Operation": link.get("operation_candidate") or "—",
                "Type": item.get("proposed_type") or cell.get("reporting_type") or "—",
                "Source row": cell["label"], "Table": location["table"],
                "Row": cell["row"], "Column": cell["column"],
                "Checks": " · ".join(reasons), "Report": report["filename"],
            }


def export(rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(rows[0])
    for row in rows:
        writer.writerow(["'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@"))
                         else v for v in row.values()])
    return out.getvalue().encode("utf-8-sig")


def preview(content, name):
    from evaluation.intake_1124 import intake
    with TemporaryDirectory() as folder:
        path = Path(folder) / "preview.pdf"
        path.write_bytes(content)
        result = intake(path)
    result["filename"] = name
    return result


def show(report, pdf=None):
    rows = list(records(report))
    scan = report["scan"]
    filename = report["filename"]
    st.subheader(filename.removesuffix(".pdf") if filename.endswith(".pdf.pdf") else filename)
    for col, (label, number) in zip(st.columns(4), [
        ("Pages", scan["pages"]), ("Tables found", scan["tables"]),
        ("Cells captured", len(rows)), ("Needs review", sum(r["Status"]=="Review" for r in rows))
    ]):
        with col.container(border=True):
            st.metric(label, number)
    st.caption("Unverified extraction · Screened cells passed automated checks. "
               "Candidates have inferred labels. Totals marked Excluded stay separate.")
    if scan["errors"] or scan["no_text"]:
        st.warning(f"Scan errors {scan['errors']} · Pages without text {scan['no_text']}")
    if not rows:
        st.info("No supported table cells found. Try a text-based PDF with dated production tables.")
        return
    key = report["pdf_digest"][:16] + ("_preview" if pdf else "_saved")
    left, middle, right = st.columns([2,1,1])
    query = left.text_input("Search",placeholder="Product, operation or row label",key=key+"q")
    metric = middle.selectbox("Metric",["All metrics"]+sorted({r["Metric"] for r in rows}),key=key+"m")
    status = right.selectbox("Status",["All statuses"]+sorted({r["Status"] for r in rows}),key=key+"s")
    selected = [r for r in rows if (metric=="All metrics" or r["Metric"]==metric)
                and (status=="All statuses" or r["Status"]==status)
                and query.strip().casefold() in " ".join(str(v) for v in r.values()).casefold()]
    if not selected:
        st.info("No matching cells. Clear the search or change the filters.")
        return
    st.caption(f"Showing {len(selected)} of {len(rows)} cells · Scroll right for source details")
    st.dataframe(selected,hide_index=True,height=min(450,40+36*len(selected)))
    st.download_button("Download filtered CSV", export(selected),
                       file_name="minesight_report.csv",mime="text/csv")
    if pdf and st.checkbox("View source page",key=key+"view"):
        import pymupdf
        page = st.selectbox("PDF page",sorted({r["Page"] for r in selected}))
        with pymupdf.open(stream=pdf,filetype="pdf") as doc:
            st.image(doc[page-1].get_pixmap(matrix=pymupdf.Matrix(1.5,1.5)).tobytes("png"))


def render_explorer():
    st.sidebar.caption("Local PDF analysis · Read only")
    st.html('<div style="color:#F5A44D;font-weight:700;letter-spacing:2px;font-size:13px">'
            'MINESIGHT &nbsp; / &nbsp; REPORTS</div>')
    st.title("Report Explorer")
    st.caption("Explore extracted tables and check the source. Previews leave the chat index and database unchanged.")
    saved = {}
    for path in sorted(REPORTS.glob("*.json"),reverse=True):
        try:
            doc = json.loads(path.read_bytes())
            if isinstance(doc,dict) and {"filename","primary","recovery","scan","pdf_digest"} <= doc.keys():
                saved.setdefault(doc["filename"],doc)
        except (ValueError,OSError,TypeError):
            continue
    mode = st.radio("Source",["Saved scans","Preview a PDF"],index=0 if saved else 1,
                    horizontal=True,label_visibility="collapsed")
    if mode=="Saved scans":
        if not saved:
            st.info("No local scans yet. Choose Preview a PDF to get started.")
            return
        name = st.selectbox("Latest scan per report",list(saved))
        show(saved[name])
        return
    upload = st.file_uploader("Choose a mining report",type=["pdf"])
    st.caption("Session preview · No Ollama required · New product names are marked for review.")
    if upload is None:
        return
    content = upload.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    if st.button("Analyse PDF",type="primary"):
        try:
            with st.spinner("Reading tables and checking source cells…"):
                st.session_state["report_preview"] = preview(content,upload.name)
        except Exception as exc:
            st.error(f"Could not read this PDF. {exc}")
            return
    current = st.session_state.get("report_preview") or {}
    if current.get("pdf_digest")==digest and current.get("filename")==upload.name:
        show(current,content)
