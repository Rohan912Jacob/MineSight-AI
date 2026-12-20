from src.embeddings import load_model
from src.semantic_search import (
    load_search_data,
    semantic_search,
    display_results
)

from src.query_decomposer import (
    decompose_query,
    identify_entities
)

def prioritise_results(results, entity):
    """Prioritise evidence mentioning the requested entity."""

    def priority(result):

        text = result["text"].lower()

        entity_match = entity.lower() in text

        table_match = result["content_type"] == "table"

        if entity_match and table_match:
            return 2

        if entity_match:
            return 1

        return 0

    return sorted(
        results,
        key=lambda result: (
            priority(result),
            result["score"]
        ),
        reverse=True
    )

def multi_query_search(
    query,
    model,
    embeddings,
    metadata,
    top_k=5,
    results_per_query=2
):
    """Retrieve balanced evidence for multiple subqueries."""

    subqueries = decompose_query(query)

    print(f"\nNumber of subqueries: {len(subqueries)}")

    # Preserve ordinary single-query retrieval
    if len(subqueries) == 1:

        return semantic_search(
            query=query,
            model=model,
            embeddings=embeddings,
            metadata=metadata,
            top_k=top_k
        )

    combined_results = []

    seen_indices = set()

    for subquery in subqueries:

        print(f"\nSearching: {subquery}")

        results = semantic_search(
            query=subquery,
            model=model,
            embeddings=embeddings,
            metadata=metadata,
            top_k=top_k
        )

        entities = identify_entities(subquery)

        if entities:
            results = prioritise_results(
                results,
                entities[0]
            )

        selected_count = 0

        for result in results:

            index = result["index"]

            # Skip previously selected records
            if index in seen_indices:
                continue

            seen_indices.add(index)

            selected_result = result.copy()

            selected_result["subquery"] = subquery

            combined_results.append(selected_result)

            selected_count += 1

            if selected_count >= results_per_query:
                break

    # Assign new citation rankings
    for rank, result in enumerate(
        combined_results,
        start=1
    ):

        result["rank"] = rank

    return combined_results

if __name__ == "__main__":

    print("\n--- MineSight AI | Multi-Query Search ---")

    model = load_model()

    embeddings, metadata = load_search_data(
        enriched=True
    )

    print(f"Loaded {len(metadata)} records.")

    while True:

        query = input("\nEnter your question: ").strip()

        if query.lower() in ["exit", "quit"]:
            break

        if not query:
            continue

        results = multi_query_search(
            query=query,
            model=model,
            embeddings=embeddings,
            metadata=metadata
        )

        print(f"\nTotal unique records: {len(results)}")

        display_results(results)