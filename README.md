# MineSight AI ⛏️

Source-backed mining report intelligence | Python · RAG · SQLite · Streamlit

MineSight AI turns publicly available mining production reports into searchable answers and interactive analytics. It combines hybrid document retrieval with structured production lookups to support questions about output, shipments and guidance while retaining reporting units, periods and source-page evidence.

## Features

- PDF text and table processing with page-level metadata.

- Semantic and keyword retrieval with local LLM-assisted answers.

- Structured SQLite lookups for supported numerical questions.

- Interactive production and guidance comparisons, source evidence and CSV exports.

- Automated tests for data processing and query behaviour.

## Current status

The public dashboard documentation covers BHP and Rio Tinto. The latest locally validated build (23 December 2026) expands coverage to Fortescue, with 100 structured SQLite records and 28 passing targeted integration checks: 12 dashboard, 8 Fortescue and 8 routing checks. This is a locally validated portfolio prototype; hosted deployment and generalisation to unfamiliar reporting formats are in progress/planned.

## Architecture

Public PDF reports → text/table extraction → cleaning and chunking → hybrid retrieval or SQLite → source-backed answers and analytics.

**Stack:** Python, PyMuPDF, sentence-transformers, BM25, Ollama, SQLite, pandas, Plotly and Streamlit.

## Try it

Use the supported reports and setup instructions in [DASHBOARD.md](DASHBOARD.md) and [SQLITE_UPDATE.md](SQLITE_UPDATE.md). With the configured environment and generated data, launch the app:

```bash
python -m streamlit run app_minesight.py
```

In Production Analytics, compare 2025 copper production against guidance, inspect source evidence, then export the selected rows. Reporting periods and bases remain visible to avoid misleading comparisons.

## Roadmap

- Reproducible hosted demo and continuous integration.

- Independent evaluation of accuracy, citations and latency.

- More adaptable report extraction and additional report coverage.

## Author

Rohan Varghese Jacob | Master of Data Science, The University of Western Australia
