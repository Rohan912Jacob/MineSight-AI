import pymupdf
from pathlib import Path


def load_pdf(pdf_path):
    """Extract text and metadata from a single PDF."""

    pages = []

    with pymupdf.open(pdf_path) as document:
        for page in document:
            page_data = {
                "text": page.get_text(),
                "filename": pdf_path.name,
                "page_number": page.number + 1
            }

            pages.append(page_data)

    return pages


def load_all_pdfs(folder_path):
    """Load all PDFs from a directory."""

    all_pages = []

    for pdf in folder_path.glob("*.pdf"):
        print(f"Loading: {pdf.name}")

        pages = load_pdf(pdf)
        all_pages.extend(pages)

    return all_pages


if __name__ == "__main__":

    folder_path = Path("data/raw")

    documents = load_all_pdfs(folder_path)

    # Display individual page information
    for page in documents:
        print(
            page["filename"],
            page["page_number"],
            len(page["text"])
        )

    # Summary statistics
    total_pages = len(documents)
    total_pdfs = len(set(page["filename"] for page in documents))
    total_characters = sum(len(page["text"]) for page in documents)

    print("\n--- Extraction Summary ---")
    print(f"Total PDFs: {total_pdfs}")
    print(f"Total pages: {total_pages}")
    print(f"Total characters: {total_characters:,}")