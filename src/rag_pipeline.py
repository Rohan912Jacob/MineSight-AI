from time import perf_counter

from src.embeddings import load_model

from src.semantic_search import load_search_data

from src.multi_query_search import multi_query_search

from src.commodity_lookup import direct_lookup

from src.query_router import (
    identify_query_type,
    get_document_inventory,
    get_company_availability,
    get_document_page_count
)

from src.prompt_builder import (
    SYSTEM_PROMPT,
    build_prompt
)

from src.llm import generate_response, MODEL_NAME
from src.ollama_manager import ensure_ollama_running


def rag_query(
    query,
    model,
    embeddings,
    metadata,
    top_k=5,
    debug=False
):
    """Retrieve relevant evidence and generate an answer."""

    start_time = perf_counter()

    query_type = identify_query_type(query)

    if query_type in [
        "document_inventory",
        "company_availability",
        "document_page_count"
    ]:

        if query_type == "company_availability":

            answer = get_company_availability(
                query,
                metadata
            )

        elif query_type == "document_page_count":

            answer = get_document_page_count(
                query,
                metadata
            )

        else:

            answer = get_document_inventory(metadata)

        elapsed = perf_counter() - start_time

        return {
            "question": query,
            "answer": answer,
            "sources": [],
            "retrieval_time": elapsed,
            "generation_time": 0,
            "total_time": elapsed,
            "input_tokens": 0,
            "output_tokens": 0,
            "tokens_per_second": 0,
            "finish_reason": "metadata_lookup"
        }

        # Handle structured commodity queries
    structured_result = direct_lookup(
        query,
        metadata
    )

    if structured_result is not None:
        return structured_result

    # Step 1: Retrieve relevant documents
    results = multi_query_search(   
    query=query,
    model=model,
    embeddings=embeddings,
    metadata=metadata,
    top_k=top_k,
    results_per_query=2
)

    retrieval_time = perf_counter() - start_time
    if debug:
        display_context(results)

    # Step 2: Construct the prompt
    prompt = build_prompt(query, results)

    # Step 3: Generate an answer
    response = generate_response(
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.1
    )

    # Step 4: Calculate total processing time
    total_time = perf_counter() - start_time
    

    return {
        "question": query,
        "answer": response["answer"],
        "sources": results,
        "retrieval_time": retrieval_time,
        "generation_time": response["response_time"],
        "total_time": total_time,
        "input_tokens": response["input_tokens"],
        "output_tokens": response["output_tokens"],
        "tokens_per_second": response["tokens_per_second"],
        "finish_reason": response["finish_reason"]
    }

def display_answer(result):
    """Display generated answer, sources and performance metrics."""

    print("\n" + "=" * 70)
    print("MINESIGHT AI")
    print("=" * 70)

    print("\nAnswer:\n")
    print(result["answer"])

    print("\n--- Retrieved Sources ---")

    for index, source in enumerate(
        result["sources"],
        start=1
    ):

        print(
            f"[{index}] "
            f"{source['filename']} | "
            f"Page {source['page_number']} | "
            f"{source['content_type']} | "
            f"Similarity: {source['score']:.4f}"
        )

    print("\n--- Performance Metrics ---")

    print(
        f"Retrieval time: "
        f"{result['retrieval_time']:.3f}s"
    )

    print(
        f"Generation time: "
        f"{result['generation_time']:.2f}s"
    )

    print(
        f"Total time: "
        f"{result['total_time']:.2f}s"
    )

    print(f"Input tokens: {result['input_tokens']}")
    print(f"Output tokens: {result['output_tokens']}")

    print(
        f"Generation speed: "
        f"{result['tokens_per_second']:.2f} tokens/s"
    )

    print(f"Finish reason: {result['finish_reason']}")

    print("=" * 70)

def display_context(results):
    """Display the evidence supplied to the language model."""

    print("\n" + "=" * 70)
    print("RETRIEVED CONTEXT")
    print("=" * 70)

    for index, source in enumerate(results, start=1):

        print(
            f"\nSource [{index}] | "
            f"Page {source['page_number']} | "
            f"{source['content_type']} | "
            f"Score: {source['score']:.4f}"
        )

        print("-" * 70)

        print(source["text"])

    print("=" * 70)

if __name__ == "__main__":

    print("\n--- MineSight AI ---")
    print("Initialising knowledge assistant...\n")
    model = load_model()

    try:
        ensure_ollama_running(MODEL_NAME)

    except RuntimeError as error:
        print(f"Startup error: {error}")
        raise SystemExit(1)

    embeddings, metadata = load_search_data(
        enriched=True
    )

    print(f"Knowledge base: {len(metadata)} records")
    print(f"Embedding dimensions: {embeddings.shape[1]}")
    print("Retrieval: Multi-query semantic search")
    print("Reranking: Entity-aware table prioritisation")
    print("Query decomposition: Enabled")
    print("Language model: Qwen3 4B Instruct")

    print("\nMineSight AI is ready.")
    print("Type 'exit' to quit.")

    while True:

        query = input("\nYou: ").strip()

        if query.lower() in ["exit", "quit"]:
            print("Closing MineSight AI.")
            break

        if not query:
            continue

        result = rag_query(
            query=query,
            model=model,
            embeddings=embeddings,
            metadata=metadata
        )

        display_answer(result)