import re
import numpy as np

from pathlib import Path
from rank_bm25 import BM25Okapi

from src.embeddings import load_records
from src.semantic_search import display_results


def tokenize(text):
    """Convert text into lowercase searchable tokens."""

    return re.findall(r"\w+", text.lower())


def build_bm25_index(metadata):
    """Build a BM25 index from document records."""

    tokenized_corpus = [
        tokenize(record["text"])
        for record in metadata
    ]

    bm25 = BM25Okapi(
        tokenized_corpus,
        k1=1.5,
        b=0.75
    )

    return bm25


def bm25_search(query, bm25, metadata, top_k=5):
    """Retrieve documents using BM25 keyword relevance."""

    tokenized_query = tokenize(query)

    scores = bm25.get_scores(tokenized_query)

    top_indices = np.argsort(scores)[::-1][:top_k]

    results = []

    for index in top_indices:

        if scores[index] <= 0:
            continue

        record = metadata[index]

        result = {
            "rank": len(results) + 1,
            "index": int(index),
            "score": float(scores[index]),
            "filename": record["filename"],
            "page_number": record["page_number"],
            "content_type": record["content_type"],
            "text": record["text"]
        }

        results.append(result)

    return results


if __name__ == "__main__":

    print("\n--- MineSight AI | BM25 Search ---")

    metadata = load_records(
        Path("data/processed/metadata.json")
    )

    bm25 = build_bm25_index(metadata)

    print(f"Indexed {len(metadata)} records.")

    while True:

        query = input("\nEnter your question: ").strip()

        if query.lower() in ["exit", "quit"]:
            break

        if not query:
            continue

        results = bm25_search(
            query,
            bm25,
            metadata,
            top_k=5
        )

        display_results(results)