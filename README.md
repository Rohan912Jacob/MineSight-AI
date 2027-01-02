# MineSight AI

**Explore mining reports, compare production and trace answers back to the source.**

MineSight is a local Streamlit application for working with operational reports. It combines structured queries, Python calculations and retrieval-augmented generation (RAG). Report Explorer also previews unfamiliar PDFs without adding their figures to the assistant’s database.

**Python · Streamlit · SQLite · Plotly · PyMuPDF · MiniLM · Ollama**

![MineSight AI assistant with report library and four suggested questions](docs/minesight-chat.png)

*Chat workspace shown with a demonstration index. Report counts and suggested questions depend on the local collection.*

## A question worth asking

> What percentage of BHP’s FY25 copper production came from Escondida?

MineSight calculates **64.70%** from 1,304.9 kt divided by 2,016.7 kt. The response shows the calculation and cites BHP’s FY2025 Operational Review, page 1. The figure describes the share of BHP’s reported production. Ownership bases can vary across operations.

## Explore the application

| Page | What you can do |
| --- | --- |
| AI Assistant | Start here. Ask questions, use suggested prompts, clarify follow-ups and export the conversation as Markdown. |
| Production Analytics | Compare commodities, periods, operating scopes and units. Inspect actual production against guidance. |
| Report Explorer | Preview a PDF or open a saved scan. Filter extracted cells, inspect source pages for uploads and export a CSV. |
| Document Management | Manage the local report collection used for retrieval. |

## Design choices

- **Traceability.** The assistant distinguishes lookups, calculations and narrative answers. Where available, results include source pages, units and reporting bases.
- **Local processing.** Chat requests use a local Ollama service. Previewing a new PDF does not require a language model. Initial model downloads may need an internet connection.
- **Separate data paths.** Document Management adds searchable reports. Report Explorer previews unverified tables. Production Analytics reads a structured snapshot.
- **Failure recovery.** The app keeps the previous chat context if a request fails and offers a retry. Report Explorer stays accessible if the index is unavailable.

## How it works

```mermaid
flowchart TD
    Q[Question and conversation context] --> R{Query router}
    R --> S[Structured lookup and calculations]
    R --> E[Evidence retrieval]
    R --> C[Clarification or coverage message]
    DB[(SQLite and report extracts)] --> S
    S --> A[Answer with sources]
    I[Indexed report passages] --> E
    E --> L[Evidence checks and local Ollama]
    L --> A
    DB --> D[Production Analytics]
    subgraph Preview
        P[New PDF] --> T[Table detection and alignment]
        T --> X[Report Explorer]
        X --> F[Filtered CSV]
    end
```

The router can use a local language model to interpret a question. Python handles numerical calculations. For narrative questions, the assistant retrieves report passages and uses them to support its response.

## Run locally

Run these commands from the repository root in a configured Python environment with the project dependencies installed. The assistant needs the local report index, embedding model and Ollama. The production dashboard needs a compatible SQLite snapshot. Report Explorer can preview a text-based PDF independently of the chat index.

```powershell
python -m streamlit run app_minesight.py
```

Open [localhost:8501](http://localhost:8501). MineSight opens in **AI Assistant**. Try **Production share** or type **hello** for suggested questions. For a quick demo, select **Report Explorer → Preview a PDF**, upload a text-based mining report and select **Analyse PDF**. Search for a product, inspect the source and download the filtered rows.

For the assistant, ensure Ollama is running and the configured model is installed. The development setup used the following model.

```powershell
ollama pull qwen3:4b-instruct-2507-q4_K_M
```

With the supported reports and index in place, rebuild the structured snapshot when source data changes.

```powershell
python -m src.production_store
```

### Optional batch screening

Supply local PDF paths. Omit `--ollama` to skip model hints.

```powershell
python -m evaluation.intake_1124 --pdf south32_2025.pdf iluka_2025.pdf --ollama
```

Saved scans appear in Report Explorer. Keep PDFs, local indexes, extracted report text and evaluation outputs out of public commits.

## Try these questions

- Which company produced the most copper in 2025?
- Rank BHP’s copper operations by production in FY25.
- What was FMG’s share of Q4 FY25 shipments?
- How much is BHP spending on Jansen Stage 1?

## Testing and limitations

```powershell
python -m unittest evaluation.test_workspace_ui evaluation.test_intake_1124 evaluation.test_recover_1123 evaluation.test_recover_1122 -v
```

The UI tests use simulated backend services and do not require actual company reports.

The development collection contained three indexed reports from BHP, Rio Tinto and Fortescue, with 266 searchable records. Separate extraction experiments used South32 and Iluka reports.

| Development check | Observed result |
| --- | --- |
| South32 | 85 of 85 proposed cells aligned with PDF text. Three additional partial cells remained unresolved. |
| Iluka | 24 of 28 partial cells aligned as candidates. Four totals were excluded. Four aligned cells had an unclear product classification. |

Alignment checks the location of extracted text. It cannot establish whether every relevant row was found or whether the financial meaning is correct. These examples informed development and do not establish accuracy on unseen reports.

When comparing companies, inspect reporting dates, ownership, wet versus dry tonnes and group versus site coverage. Missing figures are excluded from rankings. Review extracted candidates against the original report before relying on them.
