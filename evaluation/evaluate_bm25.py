from pathlib import Path
import numpy as np

from src.embeddings import load_records
from src.bm25_search import build_bm25_index, bm25_search

from evaluation.evaluate_retrieval import (
    TEST_QUESTIONS,
    is_relevant
)


def evaluate_bm25(bm25, metadata):

    hits_at_1 = 0
    hits_at_3 = 0
    hits_at_5 = 0

    reciprocal_ranks = []
    precision_scores = []

    for test_case in TEST_QUESTIONS:

        question = test_case["question"]

        results = bm25_search(
            query=question,
            bm25=bm25,
            metadata=metadata,
            top_k=5
        )

        relevant_ranks = []

        for result in results:

            if is_relevant(result, test_case):
                relevant_ranks.append(result["rank"])

        if relevant_ranks:

            first_rank = min(relevant_ranks)

            if first_rank == 1:
                hits_at_1 += 1

            if first_rank <= 3:
                hits_at_3 += 1

            hits_at_5 += 1

            reciprocal_ranks.append(1 / first_rank)

        else:
            reciprocal_ranks.append(0)

        precision_scores.append(
            len(relevant_ranks) / 5
        )

        print("\nQuestion:", question)
        print("Relevant ranks:", relevant_ranks)

    total = len(TEST_QUESTIONS)

    print("\n" + "=" * 60)
    print("BM25 RETRIEVAL EVALUATION SUMMARY")
    print("=" * 60)

    print(f"Total questions: {total}")
    print(f"Hit Rate@1: {hits_at_1 / total:.2%}")
    print(f"Hit Rate@3: {hits_at_3 / total:.2%}")
    print(f"Hit Rate@5: {hits_at_5 / total:.2%}")
    print(f"MRR@5: {np.mean(reciprocal_ranks):.4f}")
    print(
        f"Mean Precision@5: "
        f"{np.mean(precision_scores):.2%}"
    )


if __name__ == "__main__":

    print("--- MineSight AI BM25 Evaluation ---")

    metadata = load_records(
        Path("data/processed/metadata.json")
    )

    bm25 = build_bm25_index(metadata)

    evaluate_bm25(bm25, metadata)