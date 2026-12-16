import json
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.pdf_loader import load_all_pdfs
from src.text_cleaner import clean_documents
from src.embeddings import load_model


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


def chunk_documents(
    documents,
    model,
    chunk_size=220,
    chunk_overlap=40
):
    """Split documents using token-aware recursive chunking."""

    tokenizer = model.tokenizer

    def token_length(text):
        return len(
            tokenizer.encode(
                text,
                add_special_tokens=False,
                truncation=False,
                verbose=False
            )
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=token_length,
        separators=["\n\n", "\n", ". ", " ", ""]
    )

    all_chunks = []

    for page in documents:

        text = page["cleaned_text"]

        chunks = splitter.split_text(text)

        for index, chunk in enumerate(chunks):

            token_count = len(
                tokenizer.encode(
                    chunk,
                    add_special_tokens=True,
                    truncation=False,
                    verbose=False
                )
            )

            chunk_data = {
                "chunk_id": (
                    f"{page['filename']}"
                    f"_p{page['page_number']}"
                    f"_c{index + 1}"
                ),
                "filename": page["filename"],
                "page_number": page["page_number"],
                "chunk_number": index + 1,
                "content_type": "text",
                "text": chunk,
                "character_count": len(chunk),
                "token_count": token_count
            }

            all_chunks.append(chunk_data)

    return all_chunks


if __name__ == "__main__":

    folder_path = Path("data/raw")

    model = load_model()

    documents = load_all_pdfs(folder_path)

    cleaned_documents = clean_documents(documents)

    chunks = chunk_documents(
        cleaned_documents,
        model
    )

    print("\n--- Token-Aware Chunking Summary ---")

    print(f"Total pages: {len(cleaned_documents)}")
    print(f"Total chunks: {len(chunks)}")

    if chunks:

        token_counts = [
            chunk["token_count"] for chunk in chunks
        ]

        oversized = [
            chunk for chunk in chunks
            if chunk["token_count"] > model.max_seq_length
        ]

        print(f"Minimum tokens: {min(token_counts)}")
        print(f"Maximum tokens: {max(token_counts)}")

        print(
            f"Average tokens: "
            f"{sum(token_counts) / len(token_counts):.2f}"
        )

        print(f"Model limit: {model.max_seq_length}")
        print(f"Oversized chunks: {len(oversized)}")

        if not oversized:

            output_path = Path(
                "data/processed/text_chunks_token_aware.json"
            )

            save_chunks(chunks, output_path)

        else:

            print("Warning: Some chunks exceed the model limit.")

            for chunk in oversized:
                print(chunk["chunk_id"], chunk["token_count"])