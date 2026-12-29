"""MineSight AI V2 end-to-end evaluation framework."""

import argparse
import csv
import json
import math
import re
import statistics
from evaluation.build_cases_v2 import extra_checks
from collections import Counter
from datetime import datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4


HERE = Path(__file__).resolve().parent

CASE_FILE = HERE / "minesight_cases_v2.json"

OUTPUT_DIR = (
    HERE.parent
    / "data"
    / "processed"
    / "evaluations_v2"
)


# ---------------------------------------------------------
# Response classification
# ---------------------------------------------------------

def identify_route(result):
    """Identify the effective execution route."""

    route = result.get("route")
    engine = result.get("engine")

    if route in {
        "clarification",
        "unsupported",
        "structured_analytics",
        "evidence_extract",
        "metadata",
        "conversation_memory"
    }:
        return route

    if result.get("response_type") == "analytics":
        return "analytics"

    if engine == "intelligent_router":
        return route or "intelligent_router"

    if engine == "analytical_calculation":
        return "calculation"

    if engine == "sqlite":
        return "sqlite"

    if engine == "clarification":
        return "clarification"

    if engine == "evidence_extract":
        return "evidence_extract"

    if result.get("finish_reason") == "metadata_lookup":
        return "direct"

    return route or "rag"


# ---------------------------------------------------------
# Numerical screening
# ---------------------------------------------------------

def normalise_answer(text):
    """Normalise common numerical formatting."""

    text = str(text).casefold()

    text = text.replace("*", "")
    text = text.replace("−", "-")

    text = re.sub(
        r"(?<=\d),(?=\d{3}\b)",
        "",
        text
    )

    text = re.sub(
        r"\bkilotonnes?\b",
        "kt",
        text
    )

    text = re.sub(
        r"\bmillion tonnes?\b",
        "mt",
        text
    )

    return re.sub(r"\s+", " ", text).strip()


def contains_value(expected, text):
    """Check a numerical value with its expected unit."""

    expected = normalise_answer(expected)
    text = normalise_answer(text)

    match = re.fullmatch(
        r"([+-]?\d+(?:\.\d+)?)\s*(.*)",
        expected
    )

    if not match:
        return expected in text

    number = match.group(1)
    unit = match.group(2)

    if number.startswith("+"):
        number = number[1:]

    number_pattern = re.escape(number)

    if "." in number:
        number_pattern += r"0*"
    else:
        number_pattern += r"(?:\.0+)?"

    pattern = (
        r"(?<![\d.\-])"
        + number_pattern
        + r"(?![\d.])"
    )

    if unit:
        pattern += (
            r"\s*"
            + re.escape(unit)
            + r"(?!\w)"
        )

    return bool(re.search(pattern, text))


# ---------------------------------------------------------
# Chart inspection
# ---------------------------------------------------------

def identify_chart(result):
    """Determine which chart the structured response supports."""

    if result.get("response_type") == "analytics":
        return "legacy_comparison"

    if result.get("engine") not in {
        "intelligent_router",
        "analytical_calculation",
        "sqlite"
    }:
        return "none"

    if result.get("route") in {
        "clarification",
        "unsupported",
        "rag",
        "fallback"
    }:
        return "none"

    if not result.get("records"):
        return "none"

    from src.analytical_charts import build_analytical_chart

    figure = build_analytical_chart(result)

    if figure is None or not figure.data:
        return "none"

    chart_type = figure.data[0].type

    if chart_type == "pie":
        return "donut"

    if chart_type == "bar":
        return "bar"

    return chart_type


# ---------------------------------------------------------
# Answer evaluation
# ---------------------------------------------------------

def evaluate_answer(case, result, chart):
    """Apply the checks defined by an evaluation case."""

    answer = result.get("answer") or ""

    text = normalise_answer(answer)

    route = identify_route(result)

    checks = {
        "answer_present": (
            bool(answer.strip())
            and text not in {"none", "null"}
        )
    }

    expected_routes = case.get("expected_routes", [])

    if expected_routes:

        checks["route_match"] = (
            route in expected_routes
        )

    expected_intent = case.get("expected_intent")

    if expected_intent:

        plan = result.get("query_plan") or {}

        actual_intent = (
            result.get("intent")
            or plan.get("intent")
        )

        checks["intent_match"] = (
            actual_intent == expected_intent
        )

    values = case.get("values", [])

    if values:

        checks["values_present"] = all(
            contains_value(value, answer)
            for value in values
        )

    keywords = case.get("keywords", [])

    if keywords:

        checks["keywords_present"] = all(
            normalise_answer(keyword) in text
            for keyword in keywords
        )

    forbidden = case.get("forbidden", [])

    if forbidden:

        checks["forbidden_absent"] = all(
            normalise_answer(keyword) not in text
            for keyword in forbidden
        )

    expected_chart = case.get("expected_chart")

    if expected_chart is not None:

        checks["chart_match"] = (
            chart == expected_chart
        )

    expected_rows = case.get("expected_rows")

    if expected_rows is not None:

        records = (
            result.get("records")
            or result.get("data")
            or []
        )

        checks["row_count"] = (
            len(records) == expected_rows
        )

    expected_first = case.get("expected_first")

    if expected_first:

        records = result.get("records") or []

        checks["ranking_winner"] = bool(
            records
            and all(
                records[0].get(key) == value
                for key, value in expected_first.items()
            )
        )

    expected_pages = case.get("pages", {})

    if expected_pages:

        sources = result.get("sources") or []

        hits = {
            source.get("company")
            for source in sources[:5]
            if source.get("page_number")
            in expected_pages.get(
                source.get("company"), []
            )
        }

        checks["page_hit_at_5"] = bool(hits)

        checks["all_companies_hit_at_5"] = (
            hits == set(expected_pages)
        )

    if case.get("requires_citations"):

        sources = result.get("sources") or []

        references = [
            int(number)
            for number in re.findall(
                r"\[(\d+)\]",
                answer
            )
        ]

        checks["citation_ids_valid"] = (
            bool(references)
            and all(
                1 <= index <= len(sources)
                for index in references
            )
        )

    return checks


# ---------------------------------------------------------
# Conversation execution
# ---------------------------------------------------------

def execute_case(case, resources):
    """Reproduce the Streamlit conversation workflow."""

    from src.company_search import ask

    from src.conversation_state import (
        ConversationState,
        resolve_conversation,
        update_clarification_state
    )

    model, embeddings, metadata, docs = resources

    state = ConversationState()

    messages = []

    turns = []

    questions = (
        case.get("setup", [])
        + [case["question"]]
    )

    for question in questions:

        start = perf_counter()

        resolved_query = resolve_conversation(
            question,
            messages,
            docs,
            state
        )

        messages.append({
            "role": "user",
            "content": question
        })

        result = ask(
            resolved_query,
            model,
            embeddings,
            metadata,
            docs
        )

        update_clarification_state(
            state,
            resolved_query,
            result
        )

        result.setdefault(
            "response_id",
            uuid4().hex
        )

        elapsed = perf_counter() - start

        messages.append({
            "role": "assistant",
            "content": result["answer"],
            "resolved_query": resolved_query,
            "result": result
        })

        turns.append({
            "question": question,
            "resolved": resolved_query,
            "answer": result["answer"],
            "route": identify_route(result),
            "pending_type": state.pending_type,
            "seconds": round(elapsed, 6),
            "input_tokens": result.get("input_tokens"),
            "output_tokens": result.get("output_tokens")
        })

    chart = identify_chart(result)

    checks = evaluate_answer(
        case,
        result,
        chart
    )
    
    checks.update(
    extra_checks(
        case,
        result,
        identify_route(result)
    )
)

    if "expected_setup_routes" in case:

        checks["setup_routes"] = (
            [turn["route"] for turn in turns[:-1]]
            == case["expected_setup_routes"]
        )

    if "expected_pending" in case:

        checks["pending_state"] = (
            state.pending_type
            == case["expected_pending"]
        )

    if case.get("resolved_contains"):

        resolved_text = normalise_answer(
            resolved_query
        )

        checks["context_resolution"] = all(
            normalise_answer(term) in resolved_text
            for term in case["resolved_contains"]
        )

    plan = result.get("query_plan") or {}

    return {
        "id": case["id"],
        "category": case["category"],
        "question": case["question"],
        "setup": case.get("setup", []),
        "resolved": resolved_query,
        "expected": case.get("expected", ""),
        "answer": result["answer"],
        "route": identify_route(result),
        "engine": result.get("engine"),
        "intent": (
            result.get("intent")
            or plan.get("intent")
        ),
        "chart": chart,
        "seconds": turns[-1]["seconds"],
        "conversation_seconds": round(
            sum(turn["seconds"] for turn in turns),
            6
        ),
        "planning_time": result.get("planning_time"),
        "retrieval_time": result.get("retrieval_time"),
        "input_tokens": result.get("input_tokens"),
        "output_tokens": result.get("output_tokens"),
        "source_count": len(
            result.get("sources") or []
        ),
        "checks": checks,
        "screen_pass": all(checks.values()),
        "turns": turns,
        "result": result
    }


# ---------------------------------------------------------
# Performance reporting
# ---------------------------------------------------------

def print_summary(results):

    completed = [
        row for row in results
        if "error" not in row
    ]

    passed = [
        row for row in completed
        if row["screen_pass"]
    ]

    errors = len(results) - len(completed)

    print("\n" + "=" * 65)

    print("MINESIGHT AI EVALUATION V2")

    print("=" * 65)

    print(f"Total cases: {len(results)}")
    print(f"Completed: {len(completed)}")
    print(f"Errors: {errors}")

    if results:

        print(
            f"Screening pass rate: "
            f"{len(passed)}/{len(results)} "
            f"({len(passed)/len(results):.1%})"
        )

    print("\n--- Route distribution ---")

    routes = Counter(
        row["route"]
        for row in completed
    )

    for route, count in routes.most_common():

        print(f"{route}: {count}")

    print("\n--- Individual checks ---")

    check_names = sorted({
        check
        for row in completed
        for check in row["checks"]
    })

    for name in check_names:

        values = [
            row["checks"][name]
            for row in completed
            if name in row["checks"]
        ]

        print(
            f"{name}: "
            f"{sum(values)}/{len(values)} "
            f"({sum(values)/len(values):.1%})"
        )

    print("\n--- Category performance ---")

    categories = sorted({
        row["category"]
        for row in results
    })

    for category in categories:

        group = [
            row for row in results
            if row["category"] == category
        ]

        count = sum(
            row.get("screen_pass", False)
            for row in group
        )

        print(
            f"{category}: "
            f"{count}/{len(group)} "
            f"({count/len(group):.1%})"
        )

    print("\n--- Final-turn latency ---")

    for route in sorted(routes):

        times = sorted(
            row["seconds"]
            for row in completed
            if row["route"] == route
        )

        median = statistics.median(times)

        p95 = times[
            math.ceil(len(times) * 0.95) - 1
        ]

        print(
            f"{route}: n={len(times)} "
            f"median={median:.3f}s "
            f"p95={p95:.3f}s"
        )

    print("\n--- Reported token usage ---")

    turns = [
        turn
        for row in completed
        for turn in row["turns"]
    ]

    for key in ("input_tokens", "output_tokens"):

        values = [
            turn[key]
            for turn in turns
            if isinstance(turn.get(key), (int, float))
        ]

        print(
            f"{key}: {sum(values)} "
            f"({len(values)}/{len(turns)} turns reported)"
        )

    flagged = [
        row["id"]
        for row in results
        if not row.get("screen_pass", False)
    ]

    print("\nFlagged cases:", flagged)

    print(
        "\nAutomated screening results require "
        "manual answer and evidence review."
    )


# ---------------------------------------------------------
# Dataset validation
# ---------------------------------------------------------

def load_cases():

    cases = json.loads(
        CASE_FILE.read_text(
            encoding="utf-8-sig"
        )
    )

    if not isinstance(cases, list) or not cases:
        raise ValueError("Invalid evaluation dataset.")

    ids = set()
    questions = set()

    for case in cases:

        for key in (
            "id",
            "category",
            "question",
            "expected"
        ):

            if key not in case:
                raise ValueError(
                    f"Missing field: {key}"
                )

        if case["id"] in ids:
            raise ValueError(
                f"Duplicate ID: {case['id']}"
            )

        ids.add(case["id"])

        setup = case.get("setup", [])

        if not isinstance(setup, list):
            raise ValueError(
                f"Setup must be a list: {case['id']}"
            )

        if not all(
            isinstance(q, str) and q.strip()
            for q in setup + [case["question"]]
        ):
            raise ValueError(
                f"Invalid question: {case['id']}"
            )

        signature = tuple(
            normalise_answer(q)
            for q in setup + [case["question"]]
        )

        if signature in questions:
            raise ValueError(
                f"Duplicate conversation: {case['id']}"
            )

        questions.add(signature)

        if not case["expected"].strip():
            raise ValueError(
                f"Missing reference: {case['id']}"
            )

        if not any(
            key in case
            for key in (
                "expected_routes",
                "values",
                "keywords",
                "expected_first",
                "expected_intent",
                "expected_chart",
                "pages",
                "expected_pending",
                "resolved_contains"
            )
        ):
            raise ValueError(
                f"No screening criteria: {case['id']}"
            )

    return cases


# ---------------------------------------------------------
# Save evaluation evidence
# ---------------------------------------------------------

def run_evaluation(cases, resources):

    folder = OUTPUT_DIR / datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    folder.mkdir(
        parents=True,
        exist_ok=False
    )

    results = []

    csv_fields = [
        "id",
        "category",
        "setup",
        "question",
        "resolved",
        "expected",
        "answer",
        "route",
        "engine",
        "intent",
        "chart",
        "seconds",
        "conversation_seconds",
        "planning_time",
        "retrieval_time",
        "input_tokens",
        "output_tokens",
        "source_count",
        "checks",
        "screen_pass",
        "error",
        "correct",
        "citations_supported",
        "unsupported_claim",
        "notes"
    ]

    evidence_file = folder / "evidence.jsonl"

    review_file = folder / "review.csv"

    with (
        evidence_file.open(
            "w",
            encoding="utf-8"
        ) as evidence,

        review_file.open(
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as review
    ):

        writer = csv.DictWriter(
            review,
            fieldnames=csv_fields,
            extrasaction="ignore"
        )

        writer.writeheader()

        for index, case in enumerate(cases, 1):

            print(
                f"\n[{index}/{len(cases)}] "
                f"ID {case['id']} "
                f"{case['question']}",
                flush=True
            )

            try:

                row = execute_case(
                    case,
                    resources
                )

                print("Route:", row["route"])
                print("Chart:", row["chart"])
                print("Time:", row["seconds"])

                print(
                    "PASS"
                    if row["screen_pass"]
                    else "REVIEW"
                )

                for name, passed in row["checks"].items():

                    if not passed:
                        print(f"  Failed: {name}")

            except Exception as error:

                row = {
                    "id": case["id"],
                    "category": case["category"],
                    "question": case["question"],
                    "setup": case.get("setup", []),
                    "expected": case["expected"],
                    "screen_pass": False,
                    "error": (
                        f"{type(error).__name__}: {error}"
                    )
                }

                print("ERROR:", row["error"])

            results.append(row)

            evidence.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                    default=str
                ) + "\n"
            )

            evidence.flush()

            safe_row = {
                key: (
                    "'" + value
                    if isinstance(value, str)
                    and value.lstrip().startswith(
                        ("=", "+", "-", "@")
                    )
                    else value
                )
                for key, value in row.items()
            }

            writer.writerow(safe_row)

            review.flush()

    print_summary(results)

    print(f"\nResults saved in:\n{folder}")

    return results


# ---------------------------------------------------------
# Main entry point
# ---------------------------------------------------------

def main():

    parser = argparse.ArgumentParser()

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument(
        "--check",
        action="store_true"
    )

    mode.add_argument(
        "--smoke",
        action="store_true"
    )

    mode.add_argument(
        "--full",
        action="store_true"
    )

    mode.add_argument(
        "--review",
        type=Path
    )

    args = parser.parse_args()

    if args.review:

        from evaluation.evaluate_minesight import review

        review(args.review)

        return

    cases = load_cases()

    print(f"Verified {len(cases)} evaluation cases.")

    print(
        dict(
            Counter(
                case["category"]
                for case in cases
            )
        )
    )

    if not args.smoke and not args.full:
        return

    if args.smoke:

        cases = [
            case
            for case in cases
            if case.get("smoke", False)
        ]

        if not cases:
            raise ValueError(
                "No smoke cases configured."
            )

    if args.full and len(cases) != 100:
        raise ValueError(
            "Full V2 evaluation requires 100 cases."
        )

    from src.company_search import (
        catalogue,
        ROUTER_VERSION
    )

    from src.embeddings import load_model

    from src.index_manager import load_combined_index

    from src.ollama_manager import ensure_ollama_running

    from src.llm import MODEL_NAME

    embeddings, metadata = load_combined_index()

    docs = catalogue(metadata)

    companies = {
        document["company"]
        for document in docs.values()
    }

    expected_companies = {
        "BHP",
        "Rio Tinto",
        "Fortescue"
    }

    if companies != expected_companies:

        raise ValueError(
            f"Unexpected company coverage: {companies}"
        )

    print("Router:", ROUTER_VERSION)

    print("Companies:", sorted(companies))

    print("Index:", embeddings.shape)

    ensure_ollama_running(MODEL_NAME)

    model = load_model()

    resources = (
        model,
        embeddings,
        metadata,
        docs
    )

    results = run_evaluation(
        cases,
        resources
    )

    if any("error" in row for row in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()