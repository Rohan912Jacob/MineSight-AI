# MineSight 10.1 — Generalisation audit

The 9.7 development regression scored 34/50 after the questions had informed development. It is useful for detecting regressions. Transfer to new documents and question authors remains unmeasured.

## Reproduce the inventory

From the repository root run `python -m evaluation.audit_101`. The audit parses source files as Python syntax trees and uses a read-only connection to the existing snapshot. It does not import the app, read evidence text, start Ollama or alter routing. A missing snapshot skips the database section. To check another snapshot, pass `--db PATH`.

The source map points to selected decision points. A listed literal does not establish that every execution path enforces it. SQLite counts omit live PDF additions, including Rio summary rows loaded by `analytics_data.rio_details`. A missing row alone cannot establish that a report lacks the information.

## Findings in priority order

| Priority | Verified dependency | Failure risk | Recommended boundary |
|---|---|---|---|
| 1 | `production_store.build` expects BHP, one 2025 Rio report and 14 BHP quarter rows. The Fortescue adapter handles one 2025 report. | A new report may be registered and searchable but absent from the numerical store. | Track extraction status per report. Keep layout checks inside each adapter. Expose unparsed reports as text-only. |
| 1 | `analytics_data.yr` constructs FY25 or 2025 and next-year guidance. `observations` derives year ends by company. | A new year or fiscal calendar can disappear or be mislabelled. | Store period start, end, granularity, fiscal label and actual or guidance status with the fact. Unknown dates stay unknown. |
| 1 | `create_query_plan`, `validate_execution_plan` and `resolve_view` each include the same six annual and Q4 spellings. | A valid new quarter can fail at more than one layer. | Resolve user wording once and test availability against observed records. Preserve the difference between fiscal and calendar periods. |
| 2 | `company_search.scope` associates recognised entities with BHP after selected Rio exceptions. | A shared operation can silently acquire the wrong reporting company. | Resolve report, company and asset together. Ask when several reporting entities match. |
| 2 | `intent_parser` stores parallel arrays plus one period and basis. `comparison_targets` repairs selected two-company comparisons. | Relationships between companies, operations, metrics and ownership are lost. | Give each requested quantity its own target. Validate each independently before comparing. |
| 2 | `derived_metrics.INTERVALS` fixes product, site and basis combinations. `metric_followups` rebuilds context from prior wording. | New sites need code changes. A follow-up can inherit the wrong assumptions. | Store validated targets as conversation state. Apply explicit changes only. Keep deterministic arithmetic and overlap checks. |
| 3 | `report_evidence.RULES` depends on particular sentences and headings. | A paraphrased source can bypass the shortcut. | Retain exact matches as optional shortcuts. Evaluate retrieval separately from whether citations support each claim. |

## Phase 10.2 design decision

Start with a read-only catalogue shared by the parser and planner. Each target should retain company, report identifier, product, operation, metric, reporting period, ownership basis and requested unit. Record whether a field came from the question, a prior turn or a uniquely matching record. Keep unknown fields explicit. The parser proposes a request and deterministic code selects compatible facts. Do not let generated text supply numeric observations.

Introduce the catalogue alongside existing routes first. Compare its candidate selections against existing results without changing answers. Confirm the catalogue sees SQLite and supplementary PDF facts, handles duplicate reports explicitly and retains source pages. Only then migrate individual routes.

## Evaluation protocol

- Keep the original V3 baseline and 9.7 development run unchanged.
- Use synthetic variations to test invariant behaviour. Rename the company and site, change the calendar, reverse operand order, remove one basis or add a second report. The selected records should change predictably or produce a specific clarification.
- Separately measure registration, extraction, target resolution, arithmetic and citation support. Report missing extraction separately from wrong routing.
- Before measuring transfer, freeze the code and reserve unseen reports and independently written questions. Grade the first complete run, including errors and abstentions. Keep question transfer on familiar reports separate from document transfer.
