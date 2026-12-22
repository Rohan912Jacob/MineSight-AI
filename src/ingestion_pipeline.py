"""Turn a registered PDF into validated text chunks. No changes to search."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from src.document_manager import DATA, register_pdf, report_path
from src.pdf_loader import load_pdf
from src.text_cleaner import clean_documents
from src.chunking import chunk_documents


def prepare_chunks(record, model, *, data_dir=DATA):
    """Read a registered PDF, preserving physical page numbers and report identity."""
    pdf = report_path(record, data_dir)
    with pdf.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != record["document_id"] or pdf.name != record["filename"]:
        raise ValueError("The PDF no longer matches its registration.")

    pages = load_pdf(pdf)
    if len(pages) != record["page_count"]:
        raise ValueError("Page count differs from registration.")
    cleaned = [p for p in clean_documents(pages) if p["cleaned_text"].strip()]
    if not cleaned:
        raise ValueError("No text remained after cleaning.")

    chunks = chunk_documents(cleaned, model, chunk_size=220, chunk_overlap=40)
    if not chunks:
        raise ValueError("No chunks were produced.")
    expected_pages = {p["page_number"] for p in cleaned}
    if {c["page_number"] for c in chunks} != expected_pages:
        raise ValueError("Chunk coverage differs from the cleaned pages.")

    fields = ("document_id", "original_filename", "company", "title", "financial_year")
    info = {key: record[key] for key in fields}
    seen = set()
    for chunk in chunks:
        key = chunk["chunk_id"]
        if key in seen:
            raise ValueError(f"Duplicate chunk ID: {key}")
        seen.add(key)
        if not chunk["text"].strip() or chunk["filename"] != pdf.name:
            raise ValueError(f"Invalid text or filename for {key}")
        if not 0 < chunk["token_count"] <= model.max_seq_length:
            raise ValueError(f"Token count outside model limits for {key}")
        chunk.update(info)
    return chunks


def process_report(record, model, *, data_dir=DATA):
    """Publish a complete chunks.json beside this PDF after validation."""
    chunks = prepare_chunks(record, model, data_dir=data_dir)
    folder = report_path(record, data_dir).parent
    with TemporaryDirectory(dir=folder) as temp:
        staging = Path(temp) / "chunks.json"
        staging.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
        staging.replace(folder / "chunks.json")
    return chunks


def dry_run(model):
    """Exercise registration and processing in a disposable copy of the BHP data."""
    source = DATA / "raw" / "bhp_2025.pdf"
    with TemporaryDirectory() as temp:
        root = Path(temp)
        record = register_pdf(source.read_bytes(), source.name, "BHP",
                              "FY2025 Operational Review", 2025, data_dir=root)
        chunks = process_report(record, model, data_dir=root)
        saved = report_path(record, root).with_name("chunks.json")
        if json.loads(saved.read_text(encoding="utf-8")) != chunks:
            raise ValueError("The saved chunks did not match the prepared records.")

        counts = [c["token_count"] for c in chunks]
        print("\n--- MineSight AI | Ingestion dry run ---")
        print("Report:", record["original_filename"])
        print("Pages:", record["page_count"])
        print("Pages with chunks:", len({c["page_number"] for c in chunks}))
        print("Text chunks:", len(chunks))
        print("Maximum tokens:", max(counts))
        print("Model limit:", model.max_seq_length)
        print("Oversized chunks:", sum(n > model.max_seq_length for n in counts))
        print("Saved JSON verified: yes")

        baseline = DATA / "processed" / "enriched_metadata.json"
        if baseline.is_file():
            rows = json.loads(baseline.read_text(encoding="utf-8"))
            old = [r for r in rows if r.get("filename") == source.name
                   and r.get("content_type") == "text"]
            def signature(items):
                return sorted((c["page_number"], c["chunk_number"], c["text"]) for c in items)
            print("Baseline BHP text chunks:", len(old))
            print("Page numbers, chunk numbers and text match baseline:",
                  "yes" if signature(old) == signature(chunks) else "NO - review before indexing")
        else:
            print("Baseline comparison skipped: enriched_metadata.json missing.")
    print("Temporary files removed. Live index unchanged.")


if __name__ == "__main__":
    from src.embeddings import load_model
    dry_run(load_model())
