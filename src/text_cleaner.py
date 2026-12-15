import re
import unicodedata
from pathlib import Path
from src.pdf_loader import load_all_pdfs


def clean_text(text):
    """Clean extracted PDF text while preserving document structure."""

    # Normalise Unicode characters
    text = unicodedata.normalize("NFC", text)

    # Remove soft hyphens
    text = text.replace("\u00ad", "")

    # Replace non-breaking spaces
    text = text.replace("\u00a0", " ")

    # Normalise line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Remove excessive spaces and tabs
    text = re.sub(r"[ \t]+", " ", text)

    # Remove trailing spaces
    text = re.sub(r" +\n", "\n", text)

    # Reduce excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def clean_documents(documents):
    """Clean all pages while preserving original text and metadata."""

    cleaned_documents = []

    for page in documents:
        cleaned_page = page.copy()
        cleaned_page["cleaned_text"] = clean_text(page["text"])
        cleaned_documents.append(cleaned_page)

    return cleaned_documents


if __name__ == "__main__":

    folder_path = Path("data/raw")

    documents = load_all_pdfs(folder_path)
    cleaned_documents = clean_documents(documents)

    total_original = 0
    total_cleaned = 0

    for page in cleaned_documents:

        original_length = len(page["text"])
        cleaned_length = len(page["cleaned_text"])

        total_original += original_length
        total_cleaned += cleaned_length

        print(
            f"Page {page['page_number']} | "
            f"Original: {original_length} | "
            f"Cleaned: {cleaned_length} | "
            f"Removed: {original_length - cleaned_length}"
        )

    print("\n--- Cleaning Summary ---")
    print(f"Total pages: {len(cleaned_documents)}")
    print(f"Original characters: {total_original:,}")
    print(f"Cleaned characters: {total_cleaned:,}")
    print(f"Characters removed: {total_original - total_cleaned:,}")