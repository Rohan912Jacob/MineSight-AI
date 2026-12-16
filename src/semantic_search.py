import numpy as np
from pathlib import Path
from src.embeddings import load_model, load_records


def load_search_data(enriched=True):
    """Load original or enriched embeddings and metadata."""

    if enriched:

        embedding_path = Path(
            "data/processed/enriched_embeddings.npy"
        )

        metadata_path = Path(
            "data/processed/enriched_metadata.json"
        )

    else:

        embedding_path = Path(
            "data/processed/embeddings.npy"
        )

        metadata_path = Path(
            "data/processed/metadata.json"
        )

    embeddings = np.load(embedding_path)

    metadata = load_records(metadata_path)

    if len(embeddings) != len(metadata):
        raise ValueError(
            "Embedding and metadata counts do not match."
        )

    return embeddings, metadata

def semantic_search(
    query,
    model,
    embeddings,
    metadata,
    top_k=5
):
    """Retrieve records using cosine similarity."""

    # Convert question into an embedding
    query_embedding = model.encode(
        query,
        normalize_embeddings=True,
        convert_to_numpy=True
    )

    # Calculate cosine similarity
    scores = embeddings @ query_embedding

    # Rank results from highest to lowest
    top_indices = np.argsort(scores)[::-1][:top_k]

    results = []

    for rank, index in enumerate(top_indices, start=1):

        record = metadata[index]

        result = {
            "rank": rank,
            "index": int(index),
            "score": float(scores[index]),
            "filename": record["filename"],
            "page_number": record["page_number"],
            "content_type": record["content_type"],
            "text": record["text"]
        }

        results.append(result)

    return results

def display_results(results):
    """Display ranked search results."""

    for result in results:

        print("\n" + "=" * 80)

        print(
            f"Rank: {result['rank']} | "
            f"Similarity: {result['score']:.4f}"
        )

        print(f"Source: {result['filename']}")
        print(f"Page: {result['page_number']}")
        print(f"Content type: {result['content_type']}")

        print("-" * 80)

        print(result["text"])

if __name__ == "__main__":

    print("\n--- MineSight AI ---")
    print("Initialising semantic search engine...\n")

    model = load_model()

    embeddings, metadata = load_search_data()

    print(f"Loaded {len(metadata)} records.")
    print(f"Embedding dimensions: {embeddings.shape[1]}")

    print("\nSearch engine ready.")
    print("Type 'exit' to quit.")

    while True:

        query = input("\nEnter your question: ").strip()

        if query.lower() in ["exit", "quit"]:
            print("Closing MineSight AI.")
            break

        if not query:
            print("Please enter a question.")
            continue

        results = semantic_search(
            query=query,
            model=model,
            embeddings=embeddings,
            metadata=metadata,
            top_k=5
        )

        display_results(results)