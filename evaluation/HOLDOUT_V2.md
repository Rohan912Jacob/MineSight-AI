# MineSight Phase 8.14 | Holdout v2

This is a proposed 30-case transfer test on the existing BHP, Fortescue and Rio Tinto 2025 reports. The assistant that helped develop the system also drafted these questions. Some facts and intents recur. The check detects repeated final question text after removing punctuation, spaces and case differences. It cannot detect paraphrases. Report results separately from development scores. No inference about new documents, external users or general accuracy follows.

## Before inference

Place all four files in evaluation/ alongside the existing evaluation modules. Keep evaluation files out of ingestion and retrieval. Do not inspect the bank or tune on these questions before preserving the first run. Run from the project root in the activated environment.

    python -m evaluation.evaluate_holdout_v2 --check
    python -m unittest evaluation.test_holdout_v2 -v

These commands use the standard library only. They require the original 50 development, 32 holdout and 100 v2 development cases. The frozen digest normalises Windows line endings. If anything fails, resolve the file or integration issue and record the change. Keep the bank fixed.

Commit the four files before inference. Record any other working tree changes. Confirm the index contains the intended three 2025 reports and 266 records with 384 dimensions. The runner checks shape and catalogue labels. It does not verify the PDF bytes.

    python -m evaluation.evaluate_holdout_v2 --full

The full run loads the existing index, embedding model and Ollama. It uses the project's v2 execute_case(case, resources) with a blank expected field and no review notes. Each case should start with fresh conversation state. Four cases have a setup question. Only the 30 final turns count. Ignore development screening flags in the raw rows. No Streamlit server is needed.

Keep every run directory under data/processed/evaluations/holdout_v2 locally. Preserve interrupted attempts, explain any interruption and use the first complete run including errors. Never select better answers from repeated runs. The manifest records Git state, reports, model, digest and completion. Raw evidence may include report text. Do not publish it.

## Review protocol

Copy review.csv beside the original as graded.csv. Preserve row order and all non-grade fields. Use UTF-8 CSV. Check every answer against the original PDFs, including quantities, units, ownership, period, scope, chart data and resolved follow-up. Review notes are provisional hints. Prefer an independent reviewer. Accept valid alternative supporting pages and equivalent units. Document any key error without rewriting the bank.

- correct — yes or no. Require a complete response with no material unsupported claims. Appropriate abstention can be correct.
- citations_supported — yes if the cited passages support all material claims, no for missing or misleading attribution. Use na only where no claim requires a citation. Explain exclusions.
- unsupported_claim — yes if any factual claim is unsupported by the reports, otherwise no. An omission alone need not be a fabrication.
- numerical_correct — yes or no for all 21 preselected quantitative questions. Require all requested numbers with correct attribution, units, period and basis. Leave na elsewhere.
- notes — give a short reason and supporting pages for every grade. Review the exact evidence, even when a page number matches.

Execution errors automatically count as incorrect overall and on quantitative questions where relevant. Errors are excluded from the two evidence metrics. Empty responses count as errors. A refusal is a response. The scorer requires all non-error answers to be graded.

    python -m evaluation.evaluate_holdout_v2 --review "data/processed/evaluations/holdout_v2/RUN_ID/graded.csv"

Replace RUN_ID with the printed directory name. Report correct out of 30, numerical out of 21, citation support out of applicable answers, answers containing unsupported claims out of non-error answers and error count. Proposed targets are at least 26/30 correct, 19/21 numerical, 90% citation support, at most 5% unsupported answers and zero errors. Compare unrounded fractions. Once used for tuning this set becomes development data.
