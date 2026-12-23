# MineSight evaluation

Copy the three Python/JSON files and this guide into the existing evaluation directory. Run from the project root with the project environment active.

    python -m evaluation.evaluate_minesight --check
    python -m unittest evaluation.test_minesight_eval
    python -m evaluation.evaluate_minesight --smoke
    python -m evaluation.evaluate_minesight --full

The first two commands require only Python. Smoke exercises eight known cases against the local index, blocking embedding fallback. Full uses your configured MiniLM and Ollama model. No Streamlit server is needed. The intended corpus is BHP FY25 plus Rio Tinto Q4 2025, 244 records. Check the printed index size. File names may vary. Each run writes a fresh directory in data/processed/evaluations. Keep outputs local because evidence.jsonl contains report text. The runner never writes to the index.

## Reading results

Each test starts fresh. The five follow-ups run a real setup turn in isolation. Only the final turn counts. The 20 known and 30 variant questions are development checks on familiar reports, not an independent holdout. Do not claim general accuracy from this set. Freeze a separate set before tuning further.

* Completed measures execution, including refusals. Errors are logged separately and excluded from check denominators. The runner returns a nonzero code for runtime errors. Flags require inspection.
* values_present checks for requested numbers next to units, including ranges and chart rows. It may miss equivalent conversions and table headings. Swapped attribution and extra claims can pass. Use the expected notes and original pages for manual review.
* page_hit_at_5 measures whether a retrieved top-five passage has a listed company and reference page. all_companies_page_hit_at_5 requires one reference page per expected company. These page lists are examples. Other pages may support an answer. Scope checks the set of companies in returned sources. Citation ID checks only test that bracketed references exist and fall within the evidence list. These checks exclude cases without retrieved sources or reference pages.
* Refusal wording and clarification flags are heuristics. Review the full reply for invented information even if it contains a refusal.
* Timings cover resolving the final question and running ask(), including any generation. Loading resources, setup turns and rendering are excluded. Initial model warmup can affect timing.

## Manual scoring

Open review.csv. Check evidence.jsonl and the original reports. Fill yes, no or na in the following columns. Blank means pending.

- correct: Yes only for a complete answer with correct quantities, units, company, period, basis and appropriate abstention or clarification. Check chart data separately.
- citations_supported: Yes if all factual claims needing evidence have matching citations supporting them. No for missing or incorrect evidence. Use na for questions needing no report citation.
- unsupported_claim: Yes if any factual claim lacks support in the relevant documents. A wrong answer from omission alone need not contain a fabricated fact.

Save as UTF-8 comma-separated CSV. Replace the path below with your actual output path.

    python -m evaluation.evaluate_minesight --review "data/processed/evaluations/RUN_ID/review.csv"

Report graded counts, errors and pending counts alongside percentages. The unsupported-claim rate is per reviewed answer. It is not a per-claim rate.
