# MineSight question holdout v1

Use the current V3 system with the same BHP and Rio Tinto reports. These are 32 new prompts, four per category, selected after development by the same assistant that helped build the system. The documents, some facts and question patterns are familiar. This tests transfer to other questions within this two-report collection. It cannot establish performance on new reports or real user traffic.

The bank includes suggested answers and pages derived from Rio Tinto's PDF and available BHP excerpts. Keep it outside all ingestion paths. Do not inspect the keys to tune code before the first run. The runner verifies the bank digest, compares normalised question text to the original 50 prompts, and calls the existing application with questions only. Every case starts with empty history. Four have one additional setup turn. Only the final turn of each case counts.

Run from the repository root with the original evaluation files installed.

    python -m evaluation.evaluate_holdout --check
    python -m unittest evaluation.test_holdout evaluation.test_minesight_eval -v
    python -m evaluation.evaluate_holdout --full

Retain the first complete run under data/processed/evaluations/holdout_v1. The manifest records model name, report identifiers, index shape, bank digest and Git state where available. Record any interrupted runs or uncommitted code changes. A model refusal is an answer. Never rerun selected cases to replace poor answers.

## Review

Grade all 32 rows. Prefer a second reviewer who can check the original PDFs. Verify the requested period, quantity, ownership basis and operation. Accept equivalent unit conversions and other pages that actually support the answer. Check the resolved follow-up against its intended context. Mark correct yes only for complete answers without materially unsupported additions. Count errors as incorrect and report them separately. Accept an appropriate refusal on unsupported cases. Grade citations_supported separately against the actual cited passage, using na for justified abstention without factual claims. Mark unsupported_claim yes for invented facts or causal links. Write reasons in notes. Preserve the raw run and grade a copy.

    python -m evaluation.evaluate_holdout --review evaluation/results/MineSight_holdout_v1_reviewed.csv

Page hits, number matches, refusal wording and valid citation IDs are screening signals only. No flag does not imply correctness. Report the score as correct out of 32 separately from development results. Each question contributes 3.125 percentage points. Once used for tuning, this set becomes development data.
