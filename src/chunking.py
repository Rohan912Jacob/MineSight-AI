from pathlib import Path
from langchain_text_splitters import RecursiveCharacterTextSplitter
from src.pdf_loader import load_all_pdfs
from src.text_cleaner import clean_documents
import json

def save_chunks(chunks, output_path):
    """Save processed text chunks to a JSON file."""

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            chunks,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(f"Saved {len(chunks)} chunks to {output_path}")

def chunk_documents(documents, chunk_size=800, chunk_overlap=150):
    """Split cleaned documents into overlapping text chunks."""

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""]
    )

    all_chunks = []

    for page in documents:

        text = page["cleaned_text"]

        chunks = splitter.split_text(text)

        for index, chunk in enumerate(chunks):

            chunk_data = {
                    "chunk_id": f"{page['filename']}_p{page['page_number']}_c{index + 1}",
                    "filename": page["filename"],
                    "page_number": page["page_number"],
                    "chunk_number": index + 1,
                    "content_type": "text",
                    "text": chunk,
                    "character_count": len(chunk)}

            all_chunks.append(chunk_data)

    return all_chunks


if __name__ == "__main__":

    folder_path = Path("data/raw")

    documents = load_all_pdfs(folder_path)

    cleaned_documents = clean_documents(documents)

    chunks = chunk_documents(cleaned_documents)

    print("\n--- Chunking Summary ---")

    print(f"Total pages: {len(cleaned_documents)}")
    print(f"Total chunks: {len(chunks)}")

    if chunks:

        lengths = [chunk["character_count"] for chunk in chunks]

        print(f"Average chunk size: {sum(lengths) / len(lengths):.2f}")
        print(f"Smallest chunk: {min(lengths)}")
        print(f"Largest chunk: {max(lengths)}")

        for chunk in chunks[:3]:

            print(
                f"\n--- Page {chunk['page_number']} | "
                f"Chunk {chunk['chunk_number']} ---"
            )

            print(chunk["text"])

    output_path = Path("data/processed/text_chunks.json")
    save_chunks(chunks, output_path)