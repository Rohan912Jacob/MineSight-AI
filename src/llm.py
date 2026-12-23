import ollama
from time import perf_counter


MODEL_NAME = "qwen3:4b-instruct-2507-q4_K_M"


def generate_response(
    prompt,
    system_prompt="You are a helpful mining industry analyst.",
    temperature=0.1,
    response_format=None
):
    """Generate a response using a local language model."""

    start_time = perf_counter()

    response = ollama.chat(
    model=MODEL_NAME,

    **(
        {"format": response_format}
        if response_format is not None
        else {}
    ),

    messages=[
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": prompt
            }
        ],

        options={
            "temperature": temperature,
            "num_predict": 512,
            "num_ctx": 4096
        }
    )

    response_time = perf_counter() - start_time

    answer = response.message.content.strip()

    # Calculate generation speed
    tokens_per_second = (
        response.eval_count / (response.eval_duration / 1e9)
        if response.eval_duration and response.eval_count
        else 0
    )

    return {
        "answer": answer,
        "response_time": response_time,
        "input_tokens": response.prompt_eval_count,
        "output_tokens": response.eval_count,
        "tokens_per_second": tokens_per_second,
        "finish_reason": response.done_reason
    }


if __name__ == "__main__":

    question = (
        "Explain the difference between copper production "
        "and copper production guidance in two sentences."
    )

    result = generate_response(question)

    print("\n--- MineSight AI ---")

    print("\nAnswer:")
    print(result["answer"])

    print("\n--- Performance Metrics ---")

    print(f"Response time: {result['response_time']:.2f} seconds")
    print(f"Input tokens: {result['input_tokens']}")
    print(f"Output tokens: {result['output_tokens']}")
    print(f"Tokens per second: {result['tokens_per_second']:.2f}")
    print(f"Finish reason: {result['finish_reason']}")