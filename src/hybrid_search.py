from collections import defaultdict

from src.embeddings import load_model

from src.semantic_search import (
    load_search_data,
    semantic_search,
    display_results
)

from src.bm25_search import (
    build_bm25_index,
    bm25_search
)


def reciprocal_rank_fusion(
    semantic_results,
    bm25_results,
    metadata,
    k=60,
    top_k=5
):
    """Combine semantic and BM25 rankings using RRF."""

    fusion_scores = defaultdict(float)

    # Calculate semantic ranking contributions
    for result in semantic_results:

        index = result["index"]
        rank = result["rank"]

        fusion_scores[index] += 1 / (k + rank)

    # Calculate BM25 ranking contributions
    for result in bm25_results:

        index = result["index"]
        rank = result["rank"]

        fusion_scores[index] += 1 / (k + rank)

    # Sort by combined score
    ranked_indices = sorted(
        fusion_scores,
        key=fusion_scores.get,
        reverse=True
    )[:top_k]

    results = []

    for rank, index in enumerate(ranked_indices, start=1):

        record = metadata[index]

        result = {
            "rank": rank,
            "index": index,
            "score": fusion_scores[index],
            "filename": record["filename"],
            "page_number": record["page_number"],
            "content_type": record["content_type"],
            "text": record["text"]
        }

        results.append(result)

    return results

def hybrid_search(
    query,
    model,
    embeddings,
    metadata,
    bm25,
    top_k=5,
    candidate_k=20,
    rrf_k=60
):
    """Retrieve documents using hybrid search."""

    semantic_results = semantic_search(
        query=query,
        model=model,
        embeddings=embeddings,
        metadata=metadata,
        top_k=candidate_k
    )

    bm25_results = bm25_search(
        query=query,
        bm25=bm25,
        metadata=metadata,
        top_k=candidate_k
    )

    results = reciprocal_rank_fusion(
        semantic_results=semantic_results,
        bm25_results=bm25_results,
        metadata=metadata,
        k=rrf_k,
        top_k=top_k
    )

    return results

if __name__ == "__main__":

    print("\n--- MineSight AI | Hybrid Search ---")

    model = load_model()

    embeddings, metadata = load_search_data()

    bm25 = build_bm25_index(metadata)

    print(f"Indexed {len(metadata)} records.")
    print("Hybrid search ready.")

    while True:

        query = input("\nEnter your question: ").strip()

        if query.lower() in ["exit", "quit"]:
            break

        if not query:
            continue

        results = hybrid_search(
            query=query,
            model=model,
            embeddings=embeddings,
            metadata=metadata,
            bm25=bm25
        )

        display_results(results)