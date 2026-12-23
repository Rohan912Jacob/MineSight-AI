# MineSight Phase 7

This incremental patch requires the Phase 6 dashboard, SQLite backend and existing BHP and Rio reports. Save local edits before merging the files at the project root. No new dependencies.

1. Download the [June 2025 quarterly report](https://announcements.asx.com.au/asxpdf/20250724/pdf/06m2rwk1d2zgzf.pdf). Use the five-page PDF.
2. Run `python -m streamlit run app_minesight.py`. In Document Management, upload and index the report once with company Fortescue, year 2025 and title June 2025 Quarterly Production Report.
3. Stop Streamlit with Ctrl+C. Run the checks below in the activated project environment. Restart the app after rebuilding.
   
```powershell
python -m unittest discover -s tests -p "test_fortescue.py" -v
python -m src.production_store
python -m evaluation.check_dashboard
python -m evaluation.check_fortescue
python -m streamlit run app_minesight.py
```

Choose Annual shipments, Iron ore, Mt and 100% basis. Switch to Fortescue share to see the narrower scope. Annual and Q4 ore mined and processed are separate views. The dashboard reads the last successful build. An unknown layout or duplicate Fortescue 2025 registration stops this build before replacement. Keep one Fortescue 2025 report in the index.

The eight new facts come from page 2. Fortescue quantities are wet tonnes. Compare dates and scope before interpretation. No BHP shipment value is inferred. Direct Fortescue shipment questions default to annual, 100% basis and Mt. The parser is specific to the June 2025 review. Other uploads remain searchable via existing document retrieval.

The legacy evaluations assume a two-report collection and missing Fortescue coverage. Preserve them for that baseline. The new checks are regression tests and do not estimate accuracy on unseen questions.

## Router 7.1

If the PDF is already indexed, skip upload. Stop the running app, merge this package into the folder containing app_minesight.py and rebuild the snapshot. Run python -m evaluation.check_chat_routes before restarting. Open the AI Assistant and check for Router 7.1 in the sidebar. Start a new conversation. Existing chat history contains stored responses.

This check runs eight chat turns and blocks retrieval fallback. An overall winner across combined ore totals cannot be determined from the supported rows. The comparison shows separate reported measures and avoids summing across processing stages.
