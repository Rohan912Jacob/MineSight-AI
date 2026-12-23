# MineSight multi-company dashboard

Extract the files into the V4 project root. This package adds a separate Streamlit entry point and leaves your previous launchers, SQLite snapshot, and evaluation files intact. The assistant and document manager use the existing multi-company modules. The dashboard uses Streamlit, Plotly, pandas and PyMuPDF from your current project. It can open with Ollama stopped.

Run in the same activated PowerShell environment as V4.

    python -m unittest discover -s tests -p "test_analytics_data.py" -v
    python -m evaluation.check_dashboard
    python -m streamlit run app_minesight.py

The integration check compares the current index signature with the database and checks eight selections. If the index changed, rebuild with python -m src.production_store and rerun the check. The dashboard reads the last snapshot directly so it can open without loading the vector index. Run the check after an upload. The two 2025 report layouts are supported. Other uploads do not automatically gain structured rows.

## Try these views

- Annual production, Copper, Company totals. Switch kt to Mt and compare the different period ends. Use Operations to see the five BHP operations.
- Annual production, Iron ore, 100% operations. Remove Samarco for a WAIO and Pilbara comparison. These are operations with different reporting periods.
- 2025 vs guidance, Copper. The diamond shows actual output. The line marks the published interval. Values at either endpoint count as within range. Only rows with identical company, report, commodity, operation, basis and period are matched.
- 2026 guidance shows ranges only. Annual growth uses the reported year-on-year rates. Shipment views include the third-party qualifier for bauxite.
- Download CSV exports the visible selection with units, dates, source pages and report identifiers. Expand Check source passages for row evidence.

The 92-row V4 database is opened read-only. The dashboard also verifies the registered Rio PDF against its file identifier and reads 10 further observations from page 1 in memory, including copper and Pilbara totals and selected guidance. If the PDF is unavailable, a warning is shown and those observations are omitted. Only guidance stated as two bounds is shown. Group totals, operation rows and different reporting bases can overlap and are never added together.

For a rollback, start your previous Streamlit entry point again.
