# MineSight Phase 9.0 | Frozen transfer evaluation

This tests 50 new final prompts and six setup turns on the same three 2025 reports. The assistant involved in development drafted these cases with knowledge of the corpus and previous results. Some tasks and facts will be familiar. This is an internal test of transfer to new prompts. It cannot demonstrate accuracy on unseen documents or independent user traffic.

## Before the first run

Keep evaluation files outside ingestion. Avoid reading the key or changing the application based on these questions. Use the baseline Router 8.18, model and 266 × 384 index. The manifest tracks code revision, model, report identifiers and shape. These checks cannot verify byte identity of every source or index vector. The runner assumes the existing v2 execute_case function starts each case with fresh history. It passes a neutral category and empty expected answer. Grade only the final turn.

    python -m evaluation.evaluate_holdout_v3 --check
    python -m unittest evaluation.test_holdout_v3

These local checks compare normalised prompts against the four earlier banks and test scoring with fake results. They cannot rule out semantic overlap. Commit the four files before inference. Do not include private raw evidence or patch files in Git.

    python -m evaluation.evaluate_holdout_v3 --full

Only this command loads the models. Run once. The runner writes to data/processed/evaluations/holdout_v3 under a UTC timestamp. Preserve all attempts including interruptions. A completed run, even one containing errors, blocks another full run with this bank. Do not delete runs or replace poor answers. If an execution issue occurs, record it before taking any further action.

## Review

Keep the original manifest.json, evidence.jsonl and review.csv intact. Copy review.csv to graded.csv in the same folder. Use UTF-8 CSV, preserve all rows and columns, and edit only the five grade fields. Read the actual answer, resolved question, earlier turns and sources. Check charts, operations, period, units, ownership and calculations. Grade final displayed content, excluding rejected drafts. The key provides provisional hints. Verify with the original reports and allow alternative supporting passages and equivalent conversions. Prefer a second reviewer. Record any disputed key with reasons and retain the original denominator.

- correct — yes or no. Require complete, supported answers. A justified refusal can pass an unsupported question. A generic refusal on an answerable question fails.
- numerical_correct — yes or no on 31 quantitative cases. Require all requested numbers with correct attribution and scope. An abstention earns no numerical credit. Leave na on the other cases.
- citations_supported — yes when every claim needing evidence has support at the cited location, no for missing or mismatched support, na for responses requiring no report citation. Document exclusions.
- unsupported_claim — yes when any material claim lacks support, otherwise no. Missing information alone does not constitute fabrication.
- notes — include the reason and relevant source pages. Blank grades are pending. Errors count against correctness and applicable numerical denominators. Evidence metrics exclude execution errors.

    python -m evaluation.evaluate_holdout_v3 --review "data/processed/evaluations/holdout_v3/RUN_ID/graded.csv"

Report counts, errors and category performance. Previous targets translate to 43/50 correct, 28/31 quantitative, at least 90% supported citations, at most 5% of answered cases with unsupported claims, and zero errors. Keep the 30-case development score separate. Any evaluation used to tune the application becomes a development set.
