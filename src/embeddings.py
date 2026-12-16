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

if __name__ == "__main__":

    model = load_model()

    text_records = load_records(
        Path("data/processed/text_chunks.json")
    )

    table_records = load_records(
        Path("data/processed/bhp_2025_tables.json")
    )

    print("\n--- Text Chunk Token Analysis ---")

    oversized_text = analyse_tokens(text_records, model)

    print("\n--- Table Record Token Analysis ---")

    oversized_tables = analyse_tokens(table_records, model)

    print("\n--- Combined Summary ---")

    all_records = text_records + table_records

    print(f"Total records: {len(all_records)}")
    print(f"Text chunks: {len(text_records)}")
    print(f"Table records: {len(table_records)}")

    print("\n--- Oversized Records ---")

    for record in oversized_text + oversized_tables:
        print(record)