import torch
from sentence_transformers import SentenceTransformer
import numpy as np
import json
from pathlib import Path


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def load_model():
    """Load the embedding model on the available device."""

    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"Loading model on: {device}")

    model = SentenceTransformer(
        MODEL_NAME,
        device=device
    )

    return model

def load_records(file_path):
    """Load processed records from a JSON file."""

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)

def analyse_tokens(records, model):
    """Analyse token lengths before generating embeddings."""

    token_counts = []
    oversized_records = []

    for index, record in enumerate(records):

        tokens = model.tokenizer(
            record["text"],
            truncation=False,
            add_special_tokens=True
        )

        token_count = len(tokens["input_ids"])

        token_counts.append(token_count)

        if token_count > model.max_seq_length:

            oversized_records.append({
                "index": index,
                "filename": record["filename"],
                "page": record["page_number"],
                "tokens": token_count
            })

    print(f"Total records: {len(records)}")

    if not token_counts:
        return oversized_records

    print(f"Minimum tokens: {min(token_counts)}")
    print(f"Maximum tokens: {max(token_counts)}")
    print(f"Average tokens: {np.mean(token_counts):.2f}")
    print(f"Model limit: {model.max_seq_length}")
    print(f"Oversized records: {len(oversized_records)}")

    return oversized_records

def generate_embeddings(records, model):
    """Generate normalised embeddings for all records."""

    texts = [record["text"] for record in records]

    embeddings = model.encode(
        texts,
        batch_size=16,
        show_progress_bar=True,
        normalize_embeddings=True,
        convert_to_numpy=True
    )

    return embeddings

def save_embeddings(embeddings, output_path):
    """Save the embedding matrix as a NumPy file."""

    output_path.parent.mkdir(parents=True, exist_ok=True)

    np.save(output_path, embeddings)

    print(f"Embeddings saved to {output_path}")

def save_metadata(records, output_path):
    """Save records in the same order as their embeddings."""

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            records,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(f"Metadata saved to {output_path}")


if __name__ == "__main__":

    model = load_model()

    text_records = load_records(
        Path("data/processed/text_chunks_token_aware.json")
    )

    table_records = load_records(
        Path("data/processed/bhp_2025_tables.json")
    )

    all_records = text_records + table_records

    print("\n--- Dataset Summary ---")
    print(f"Text records: {len(text_records)}")
    print(f"Table records: {len(table_records)}")
    print(f"Total records: {len(all_records)}")

    # Validate token lengths
    oversized = analyse_tokens(all_records, model)

    if oversized:
        raise ValueError("Some records exceed the model token limit.")

    # Generate embeddings
    embeddings = generate_embeddings(all_records, model)

    print("\n--- Embedding Summary ---")
    print(f"Embedding shape: {embeddings.shape}")
    print(f"Data type: {embeddings.dtype}")
    print(f"Memory usage: {embeddings.nbytes / 1024:.2f} KB")

    # Verify normalisation
    magnitudes = np.linalg.norm(embeddings, axis=1)

    print(f"Minimum magnitude: {magnitudes.min():.6f}")
    print(f"Maximum magnitude: {magnitudes.max():.6f}")

    # Save embeddings and metadata
    save_embeddings(
        embeddings,
        Path("data/processed/embeddings.npy")
    )

    save_metadata(
        all_records,
        Path("data/processed/metadata.json")
    )