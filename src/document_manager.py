"""Local PDF registration for MineSight AI. Registration does not change search."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

DATA = Path(__file__).resolve().parents[1] / "data"


class DuplicateReport(ValueError):
    """The same bytes already exist in the original or uploaded collection."""


def _validate_fields(filename, company, title, year):
    for field, value in (("filename", filename), ("company", company), ("title", title)):
        if not isinstance(value, str) or not value.strip() or not value.isprintable():
            raise ValueError(f"Enter a valid {field}.")
    if (not filename.lower().endswith(".pdf") or not filename[:-4].strip()
            or any(c in filename for c in "/\\:")):
        raise ValueError("Supply a PDF filename without a directory.")
    if not re.fullmatch(r"[1-9][0-9]{3}", str(year)):
        raise ValueError("Use a four-digit financial year, such as 2025.")


def inspect_pdf(content):
    """Count all pages, including blank pages. Require some extractable text."""
    if not isinstance(content, bytes) or not content:
        raise ValueError("No PDF bytes supplied.")
    if b"%PDF-" not in content[:1024]:
        raise ValueError("Missing PDF header.")
    try:
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            if not pdf.is_pdf or pdf.needs_pass or pdf.page_count == 0:
                raise ValueError("Provide a readable PDF without a password.")
            readable = sum(bool(page.get_text().strip()) for page in pdf)
            if not readable:
                raise ValueError("No extractable text. Run OCR before uploading this PDF.")
            return {"page_count": pdf.page_count, "text_pages": readable}
    except (RuntimeError, pymupdf.FileDataError) as error:
        raise ValueError("Could not read the PDF.") from error


def list_reports(data_dir=DATA):
    """Return registered uploads only. The original index remains independent."""
    folder = Path(data_dir) / "processed" / "uploads"
    reports = []
    for path in sorted(folder.glob("*/report.json")):
        if re.fullmatch(r"[0-9a-f]{64}", path.parent.name):
            reports.append(json.loads(path.read_text(encoding="utf-8")))
    return reports


def register_pdf(content, filename, company, title, year, *, data_dir=DATA):
    """Register uploaded bytes. Use uploaded_file.getvalue() in Streamlit."""
    _validate_fields(filename, company, title, year)
    if not isinstance(content, bytes) or not content:
        raise ValueError("No PDF bytes supplied.")
    data_dir = Path(data_dir)
    key = hashlib.sha256(content).hexdigest()
    folder = data_dir / "processed" / "uploads"
    destination = folder / key
    if destination.exists():
        raise DuplicateReport("This PDF has already been registered.")
    for original in (data_dir / "raw").glob("*"):
        if original.is_file() and original.suffix.lower() == ".pdf":
            if original.stat().st_size == len(content):
                with original.open("rb") as f:
                    if hashlib.file_digest(f, "sha256").hexdigest() == key:
                        raise DuplicateReport(f"Already in the original collection as {original.name}.")

    details = inspect_pdf(content)
    record = {
        "document_id": key, "original_filename": filename,
        "filename": key + ".pdf", "company": company.strip(),
        "title": title.strip(), "financial_year": int(year),
        "size_bytes": len(content), "status": "registered",
        "registered_at": datetime.now(timezone.utc).isoformat(), **details,
    }
    # A unique stored filename also keeps load_pdf() and chunk IDs unambiguous.
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder, prefix=".pending-") as temp:
        stage = Path(temp)
        (stage / record["filename"]).write_bytes(content)
        (stage / "report.json").write_text(
            json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        try:
            stage.rename(destination)
        except OSError as exc:
            if destination.exists():
                raise DuplicateReport("This PDF has already been registered.") from exc
            raise
    return record


def report_path(record, data_dir=DATA):
    key = record["document_id"]
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise ValueError("Invalid document ID.")
    return Path(data_dir) / "processed" / "uploads" / key / (key + ".pdf")


if __name__ == "__main__":
    import unittest
    from src.pdf_loader import load_pdf

    def sample(text="Sample report", locked=False):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((72, 72), text)
            doc.new_page()
            if locked:
                return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256,
                                   owner_pw="example-owner", user_pw="example-user")
            return doc.tobytes()

    class DocumentTests(unittest.TestCase):
        def setUp(self):
            temp = TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            self.data = Path(temp.name)
            self.pdf = sample()

        def add(self, content, name="report.pdf", year=2025):
            return register_pdf(content, name, "Example", "Review", year, data_dir=self.data)

        def test_loader_and_page_counts(self):
            record = self.add(self.pdf)
            self.assertEqual(list_reports(self.data), [record])
            self.assertEqual((record["page_count"], record["text_pages"]), (2, 1))
            pages = load_pdf(report_path(record, self.data))
            self.assertEqual(pages[0]["filename"], record["filename"])
            self.assertIn("Sample report", pages[0]["text"])

        def test_renamed_duplicate(self):
            self.add(self.pdf)
            with self.assertRaises(DuplicateReport):
                self.add(self.pdf, "renamed.PDF")
            self.assertEqual(len(list_reports(self.data)), 1)

        def test_original_collection(self):
            raw = self.data / "raw"
            raw.mkdir()
            (raw / "bhp_2025.pdf").write_bytes(self.pdf)
            with self.assertRaises(DuplicateReport):
                self.add(self.pdf)
            self.assertEqual(list_reports(self.data), [])

        def test_same_name_different_content(self):
            a = self.add(self.pdf)
            b = self.add(sample("Second report"))
            self.assertNotEqual(a["filename"], b["filename"])
            self.assertEqual(report_path(a, self.data).read_bytes(), self.pdf)

        def test_invalid_inputs(self):
            for name in ["report.txt", "../report.pdf", r"..\report.pdf"]:
                with self.assertRaises(ValueError):
                    self.add(self.pdf, name)
            for content in [b"", b"fake pdf", b"%PDF-1.7 broken"]:
                with self.assertRaises(ValueError):
                    self.add(content)
            with self.assertRaises(ValueError):
                self.add(self.pdf, year="FY25")
            self.assertEqual(list_reports(self.data), [])

        def test_blank(self):
            with self.assertRaisesRegex(ValueError, "OCR"):
                self.add(sample(" "))

        def test_password(self):
            with self.assertRaisesRegex(ValueError, "password"):
                self.add(sample(locked=True))

        def test_existing_index_untouched(self):
            folder = self.data / "processed"
            folder.mkdir()
            for name in ("enriched_metadata.json", "enriched_embeddings.npy"):
                (folder / name).write_bytes(b"original")
            self.add(self.pdf)
            for name in ("enriched_metadata.json", "enriched_embeddings.npy"):
                self.assertEqual((folder / name).read_bytes(), b"original")

    unittest.main(verbosity=2)
