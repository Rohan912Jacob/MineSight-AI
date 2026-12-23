# MineSight production lookup

Apply to the V3 retrieval version with src/production_lookup.py present. Keep a copy of any uncommitted edits to src/company_search.py and src/answer_checks.py before replacing those files. Copy the src, tests and evaluation folders into the project root. No new packages are required.

Run in the activated project environment.

    python -m unittest discover -s tests -p "test_production_store.py" -v
    python -m src.production_store
    python -m evaluation.check_production_store

Restart Streamlit to load the updated Python modules. The existing index and charts are unchanged. The new local file data/processed/minesight_production_v1.sqlite3 is generated from the index and registered PDF. Keep it out of Git. Rebuild after indexing changes. A missing or stale database falls back to existing routes. A failed build leaves the previous file in place. To disable the new route, move the generated file outside data/processed. To roll back the code restore the two replaced files.

BHP extraction uses the 14 labelled FY25 summary rows and a separate Samarco reporting basis from page 4. Rio Tinto extraction uses the 2025 fourth quarter report's production tables on pages 8 and 11 and selected 2026 production guidance rows on page 2. The rules target these report layouts. Adding a new report format requires another adapter. The lookup covers selected single-company production, growth, guidance and shipment questions. It recognises explicit years, labelled operations, units and reporting bases. Existing chart, company comparison and text search routes remain available. Query text is never executed as SQL.

In evidence.jsonl the nested result.engine field identifies SQLite responses. Existing evaluations count them under direct. For RAG retries result.rejected_drafts contains rejected answer text and validation reasons. Treat drafts as unverified and keep raw logs local.

After the checks, use python -m evaluation.evaluate_holdout --full for regression testing. The 32 cases were used during development of this patch. Preserve the initial 20/32 score and reserve separate questions for independent evaluation. The original development checker expects Rio alumina rounded to 7.6 Mt. The detailed page 8 table gives 7.593 Mt. Check source precision before grading.
