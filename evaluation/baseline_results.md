# Semantic Search Baseline Evaluation

## Dataset

- Document: BHP FY2025 Operational Review
- Total pages: 14
- Text chunks: 86
- Structured table records: 14
- Total indexed records: 100
- Evaluation questions: 10

## Configuration

- Embedding model: all-MiniLM-L6-v2
- Embedding dimensions: 384
- Chunk size: 220 tokens
- Chunk overlap: 40 tokens
- Similarity metric: Cosine similarity

## Results

| Metric | Score |
|---|---:|
| Hit Rate@1 | 80% |
| Hit Rate@3 | 80% |
| Hit Rate@5 | 100% |
| MRR@5 | 0.8450 |
| Mean Precision@5 | 32% |

## Observations

Retrieval performance was strongest for general production
and project expenditure queries.

Questions involving Escondida and Antamina returned the
first relevant result at ranks 4 and 5 respectively.

## Limitations

Evaluation uses a small, single-document dataset with
automated keyword and answer matching.

## Next Experiment

Evaluate hybrid retrieval combining BM25 keyword search
and dense semantic embeddings using Reciprocal Rank Fusion.