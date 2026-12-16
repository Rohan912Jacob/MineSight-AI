from pathlib import Path

from src.embeddings import (
    load_model,
    load_records,
    generate_embeddings,
    save_embeddings,
    save_metadata,
    analyse_tokens
)

from src.semantic_search import semantic_search
from src.bm25_search import build_bm25_index, bm25_search
from src.hybrid_search import hybrid_search

from evaluation.evaluate_retrieval import evaluate_retrieval


if __name__ == "__main__":

    print("--- MineSight AI | Metadata Enrichment Evaluation ---")

    model = load_model()

    # Load existing text chunks
    text_records = load_records(
        Path("data/processed/text_chunks_token_aware.json")
    )

    # Load enriched table records
    table_records = load_records(
        Path("data/processed/enriched_tables.json")
    )

    metadata = text_records + table_records

    print(f"\nTotal records: {len(metadata)}")

    # Validate token lengths
    oversized = analyse_tokens(metadata, model)

    if oversized:
        raise ValueError("Token limit exceeded.")

    # Generate new embeddings
    embeddings = generate_embeddings(metadata, model)

    # Preserve original embeddings
    save_embeddings(
        embeddings,
        Path("data/processed/enriched_embeddings.npy")
    )

    save_metadata(
        metadata,
        Path("data/processed/enriched_metadata.json")
    )

    # Rebuild BM25 index
    bm25 = build_bm25_index(metadata)

    # Define retrieval methods
    search_methods = {

        "Semantic": lambda query: semantic_search(
            query, model, embeddings, metadata, top_k=5
        ),

        "BM25": lambda query: bm25_search(
            query, bm25, metadata, top_k=5
        ),

        "Hybrid": lambda query: hybrid_search(
            query, model, embeddings, metadata, bm25,
            top_k=5
        )
    }

    all_metrics = []

    for name, search_function in search_methods.items():

        metrics = evaluate_retrieval(
            search_function,
            name
        )

        all_metrics.append(metrics)

    print("\n" + "=" * 80)
    print("ENRICHED RETRIEVAL PERFORMANCE")
    print("=" * 80)

    print(
        f"{'Method':<12}"
        f"{'Hit@1':<12}"
        f"{'Hit@3':<12}"
        f"{'Hit@5':<12}"
        f"{'MRR@5':<12}"
        f"{'Precision@5':<12}"
    )

    for result in all_metrics:

        print(
            f"{result['method']:<12}"
            f"{result['hit@1']:<12.2%}"
            f"{result['hit@3']:<12.2%}"
            f"{result['hit@5']:<12.2%}"
            f"{result['mrr@5']:<12.4f}"
            f"{result['precision@5']:<12.2%}"
        )