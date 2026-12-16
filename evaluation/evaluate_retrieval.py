from src.embeddings import load_model
from src.semantic_search import load_search_data, semantic_search


TEST_QUESTIONS = [
    {
        "question": "How much is BHP spending on Jansen Stage 1?",
        "expected_pages": [1, 6],
        "keywords": ["jansen", "stage 1"],
        "answers": ["7.0 bn", "7,000"]
    },
    {
        "question": "What was BHP's total copper production in FY25?",
        "expected_pages": [1],
        "keywords": ["copper"],
        "answers": ["2,016.7"]
    },
    {
        "question": "How much iron ore did BHP produce in FY25?",
        "expected_pages": [1],
        "keywords": ["iron ore"],
        "answers": ["263.0"]
    },
    {
        "question": "What was Escondida's copper production in FY25?",
        "expected_pages": [1],
        "keywords": ["escondida"],
        "answers": ["1,304.9"]
    },
    {
        "question": "When is Jansen Stage 1 expected to start production?",
        "expected_pages": [1, 6],
        "keywords": ["jansen", "stage 1"],
        "answers": ["mid-cy27"]
    },
    {
        "question": "What is BHP's copper production guidance for FY26?",
        "expected_pages": [1],
        "keywords": ["copper"],
        "answers": ["1,800", "1.8 to 2.0"]
    },
    {
        "question": "How much nickel did BHP produce in FY25?",
        "expected_pages": [1],
        "keywords": ["nickel"],
        "answers": ["30.2"]
    },
    {
        "question": "What was the production of Pampa Norte in FY25?",
        "expected_pages": [1],
        "keywords": ["pampa norte"],
        "answers": ["267.6"]
    },
    {
        "question": "How much copper did Antamina produce in FY25?",
        "expected_pages": [1],
        "keywords": ["antamina"],
        "answers": ["118.9"]
    },
    {
        "question": "What percentage of Jansen Stage 1 is complete?",
        "expected_pages": [1, 6],
        "keywords": ["jansen", "stage 1"],
        "answers": ["68%"]
    }
]

def is_relevant(result, test_case):
    """Check whether a result contains expected evidence."""

    text = result["text"].lower()

    correct_page = (
        result["page_number"] in test_case["expected_pages"]
    )

    keyword_match = all(
        keyword.lower() in text
        for keyword in test_case["keywords"]
    )

    answer_match = any(
        answer.lower() in text
        for answer in test_case["answers"]
    )

    return correct_page and keyword_match and answer_match

def evaluate_retrieval(model, embeddings, metadata):

    hits_at_1 = 0
    hits_at_3 = 0
    hits_at_5 = 0

    reciprocal_ranks = []
    precision_scores = []

    for test_case in TEST_QUESTIONS:

        question = test_case["question"]

        results = semantic_search(
            query=question,
            model=model,
            embeddings=embeddings,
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
    print("RETRIEVAL EVALUATION SUMMARY")
    print("=" * 60)

    print(f"Total questions: {total}")
    print(f"Hit Rate@1: {hits_at_1 / total:.2%}")
    print(f"Hit Rate@3: {hits_at_3 / total:.2%}")
    print(f"Hit Rate@5: {hits_at_5 / total:.2%}")

    print(
        f"MRR@5: "
        f"{sum(reciprocal_ranks) / total:.4f}"
    )

    print(
        f"Mean Precision@5: "
        f"{sum(precision_scores) / total:.2%}"
    )

if __name__ == "__main__":

    print("--- MineSight AI Retrieval Evaluation ---")

    model = load_model()

    embeddings, metadata = load_search_data()

    evaluate_retrieval(
        model,
        embeddings,
        metadata
    )