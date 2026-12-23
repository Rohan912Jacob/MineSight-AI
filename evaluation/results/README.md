# MineSight development benchmark

These two fixed snapshots cover the same 50 questions on the BHP FY2025 Operational Review and Rio Tinto Fourth Quarter Operations Review 2025. The local index contained 244 records. The model was Qwen3 4B Instruct via Ollama. The AI assistant graded the answers using saved evidence and report excerpts. The project owner has not independently verified every grade.

| Snapshot | Run | Correct | Citations supported | Answers containing unsupported claims |
|---|---|---:|---:|---:|
| MineSight_reviewed.csv | 20261223_172808_178901 | 28/50 | 21/40 | 10/50 |
| MineSight_reviewed_v2.csv | 20261223_174838_732843 | 42/50 | 32/40 | 2/50 |

The second run added structured numerical lookups. Both runs predate the hybrid retrieval patch. The 14 improvements are on development questions used to guide changes. A fresh holdout set is needed to estimate performance on unseen questions.

The correctness grade requires a complete answer with the correct period, units, reporting basis and material qualifications. An appropriate refusal can pass. Extra unsupported claims can fail an otherwise correct response. Citation scoring excludes 10 cases marked na. A missing required answer with no supporting citation counts as unsupported for citation scoring. The notes document individual decisions.

From the repository root, summarise either snapshot with the existing evaluator.

    python -m evaluation.evaluate_minesight --review evaluation/results/MineSight_reviewed.csv
    python -m evaluation.evaluate_minesight --review evaluation/results/MineSight_reviewed_v2.csv

These commands count saved grades. They do not rerun the model. Keep raw evidence and timestamped runs under data/processed/evaluations/ locally. Review future snapshots for private data before committing them.
