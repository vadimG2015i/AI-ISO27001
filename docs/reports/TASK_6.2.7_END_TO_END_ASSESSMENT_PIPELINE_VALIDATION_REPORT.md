# TASK 6.2.7 — End-to-End Assessment Pipeline Validation & Operational Readiness

Status: **PASS (deterministic FakeLLM E2E); live LLM smoke NOT RUN; PDF visual
inspection NOT performed**
Date: 2026-11-26
Scope: validation and defect fixes on top of TASK 6.2.1–6.2.6. No new
architecture, no new dependencies, no commits.

## 1. Actually validated E2E route

```
DocumentService.ingest_document (upload_dir, MIME/hash validation, audit)
  -> AutomationCenterService.execute_workflow(document_id=...)
     -> AutomationService (RBAC + trusted context + project access)
        -> extract -> prepare -> chunk -> analyze (real Automation Core)
           -> SemanticDocumentAnalyzer
              -> SemanticAnalysisEngine (real Pydantic validation, quote/offset checks)
                 -> ScriptedLLMClient (LLMClient contract, deterministic)
              -> collector
        -> FindingsService.persist_records (project-scoped, idempotent)
  -> FindingsService.transition_status (RBAC + Audit)
  -> AssessmentReportService.generate_report / generate_new_version (immutable snapshot)
  -> AssessmentReportExportService.export_report (PDF/DOCX/XLSX, atomic storage, SHA-256)
  -> get_export_download (checksum verified)
```

The test LLM is a real `LLMClient` implementation invoked by the engine; it does
not bypass the engine, adapter, AutomationService or FindingsService.

## 2. Test documents used

| Document | Type | Chunks | Findings | Evidence | Source locations | Notes |
|---|---|---|---|---|---|---|
| `matrix.docx` | DOCX (headings, table, sections, Cyrillic) | 1 | 1 | 1 | ≥1 (paragraph) | baseline |
| `matrix.pdf` | PDF (extractable text, Cyrillic) | 1 | 1 | 1 | 1 (page) | baseline |
| `matrix.xlsx` | XLSX (2 sheets, cells) | 1 | 1 | 1 | 1 (sheet/cell) | baseline |
| `long.docx` | DOCX, >2000 chars | ≥2 | ≥1 | ≥1 | ≥1 | quote in first chunk; later chunks yield no duplicate finding |
| `insufficient.docx` | DOCX, no assessable content | 1 | 0 | 0 | 0 | analysis completes with empty findings |
| `contradiction.docx` | DOCX, conflicting statements | 1 | 1 (`CONTRADICTION`) | 1 | 1 | category from LLM, not a human verdict |
| missing-coordinates case | DOCX with provenance rows removed | 1 | 1 | 1 | 0 | report shows `fragment only`, never invents coordinates |

All documents are generated in-test from safe fixtures; no real customer data.

## 3. FakeLLM E2E results

`tests/integration/test_e2e_assessment_pipeline.py::test_full_e2e_pipeline`:

* engine called the scripted client (`call_count >= 1`);
* `SemanticAnalysisRun.document_id == Document.id`;
* finding project/analysis/document linkage correct;
* evidence quote is a verbatim substring of the source chunk and
  `chunk.text[start:end] == quote`;
* source location persisted (DOCX paragraph);
* finding status is `NEW` after analysis (LLM cannot self-approve);
* human review `NEW -> UNDER_REVIEW -> ACCEPTED` with Audit rows;
* analyst cannot `ACCEPTED` (RBAC denial);
* report counts and category/status separation correct;
* changing the finding after report creation does not alter the old snapshot;
  `generate_new_version` creates v2 with the new status;
* PDF/DOCX/XLSX exported from the selected snapshot; downloaded SHA-256 matches
  stored and recomputed hashes;
* snapshot JSON unchanged after all exports;
* content parity: six PDF sections, Cyrillic, DOCX headings, XLSX six sheets.

Result: **PASS**.

## 4. Live LLM smoke test

**NOT RUN.** No real provider is configured (`llm_provider` is not a live
provider in this environment), and the test is opt-in via `RUN_LIVE_LLM=1`.
The test skips with an explicit `NOT RUN` reason; FakeLLM results are not
presented as live verification.

## 5. Findings and Evidence integrity

Validated in the E2E and matrix tests:

* finding → project/document/analysis correct;
* evidence → existing finding;
* quote present in chunk and offsets exact;
* source locations passed through to report/UI;
* page/paragraph/sheet/cell coordinates preserved where available;
* missing coordinates are not fabricated;
* unknown requirement references become limitations, not confirmed refs
  (covered by 6.2.5 tests);
* re-running persistence is idempotent (6.2.2 tests);
* LLM cannot set `ACCEPTED`/`REJECTED`.

## 6. Human Review

`NEW`, `UNDER_REVIEW`, `ACCEPTED`, `REJECTED`, `NEEDS_MORE_EVIDENCE` transitions
are covered by existing service tests; E2E exercises `UNDER_REVIEW` and
`ACCEPTED` with Audit and RBAC. `REJECTED` is exercised in the versioning flow.

## 7. Assessment Report

* single-document, multi-document and multi-analysis scopes validated;
* category and human-review status displayed separately;
* `ACCEPTED`/`REJECTED` shown correctly; no automatic ISO conformity verdict;
* evidence and source locations present;
* limitations present;
* snapshot reproducible and immutable; new version does not rewrite the old.

## 8. PDF / DOCX / XLSX

* PDF: six sections, Cyrillic, page numbers, repeating table headers, long
  quotes wrapped; verified by `pypdf` text extraction.
* DOCX: real heading styles, tables, TOC field, core properties; reopened with
  `python-docx`.
* XLSX: six sheets, row counts match snapshot, requirement links, formula
  injection forced to text, empty cells blank; opened with `openpyxl`.
* Export does not modify the snapshot (asserted).

**Visual PDF inspection was NOT performed** (no PDF rasterizer installed). Only
structure and content were verified programmatically. Sample artifacts were
generated to `_evidence_06_2_7/` (`sample_report.pdf/.docx/.xlsx` + `sha256.json`).

## 9. RBAC and security

E2E `test_project_isolation_and_substitution` and existing tests verify:

* cross-project user cannot read report/export/download;
* `project_id` substitution denied;
* `report_id`/`export_id` substitution -> not found;
* auditor cannot export but can list;
* trusted context revalidated by services;
* UI uses services only; `storage_path` never in DTOs/UI.

## 10. UI tests

Existing fake-Streamlit tests cover Findings Review, Assessment Reports list/
detail/generate, export buttons and download buttons
(`tests/integration/test_findings_review_ui.py`,
`tests/integration/test_assessment_reports_ui.py`). Manual browser/Playwright
verification was **not** performed (not available/authorized).

## 11. Defects found and fixed

1. **Finding→document linkage missing**: `SemanticDocumentAnalyzer` always set
   `document_id=None`, so findings could not be tied to the uploaded document.
   Fixed additively:
   * `analysis/context.py`: `use_document_id` / `get_current_document_id`;
   * `analyzer_adapter.py`: passes the current document id;
   * `document_analysis.py`: optional `document_id` input, publishes it and
     falls back to the outer context instead of shadowing it with `None`;
   * `AutomationCenterService.execute_workflow`: optional `document_id` hint.
2. **Export orphan risk**: a file was written before DB metadata; a metadata
   failure left an orphan. `export_report` now unlinks the written file on any
   failure (compensation). Covered by
   `test_export_failure_leaves_no_orphan`.
3. **Handler shadowing**: the analysis handler overwrote an outer document id
   with `None`; fixed with `input_model.document_id or get_current_document_id()`.

No existing public contract was removed; changes are additive/optional.

## 12. Remaining limitations

* Live LLM quality unverified (NOT RUN).
* PDF visual layout not inspected; no rasterizer installed.
* Manual UI/browser testing not performed.
* DOCX TOC requires Word/LibreOffice to update fields.
* Long documents produce findings only for chunks containing the quote; other
  chunks are analyzed but yield no finding (expected, not a defect).
* Full repository suite still has unrelated pre-existing failures in the working
  tree; no new failures introduced.

## 13. Exact commands and results

```
pytest tests/integration/test_e2e_assessment_pipeline.py
-> 5 passed, 1 skipped

pytest tests/unit/reports tests/unit/analysis tests/unit/services tests/unit/automation/tasks \
       tests/integration/analysis tests/integration/services \
       tests/integration/test_findings_review_ui.py tests/integration/test_assessment_reports_ui.py \
       tests/integration/test_e2e_assessment_pipeline.py \
       tests/integration/automation/test_iso_document_processing_workflow.py \
       tests/unit/test_provenance_extraction.py
-> 361 passed, 1 skipped

ruff check tests/integration/test_e2e_assessment_pipeline.py src/iso_assistant/analysis \
       src/iso_assistant/automation/tasks/iso27001/document_analysis.py \
       src/iso_assistant/services/automation_center_service.py \
       src/iso_assistant/services/assessment_report_export_service.py
-> All checks passed
```

Sample artifact generation (temporary script, not committed):
`_evidence_06_2_7/sample_report.pdf` (86 KB),
`sample_report.docx` (39 KB), `sample_report.xlsx` (9.8 KB), `sha256.json`.

## 14. Changed / new files

New:
`tests/integration/test_e2e_assessment_pipeline.py`,
`_evidence_06_2_7/` sample artifacts,
this report.

Modified:
`src/iso_assistant/analysis/context.py`,
`src/iso_assistant/analysis/analyzer_adapter.py`,
`src/iso_assistant/automation/tasks/iso27001/document_analysis.py`,
`src/iso_assistant/services/automation_center_service.py`,
`src/iso_assistant/services/assessment_report_export_service.py`.

No git reset/checkout/clean/stash/restore, no commit/push, no dependency installs,
no deletion of existing artifacts or user data.

## 15. Conclusion

The deterministic E2E path is confirmed from document upload through analysis,
findings/evidence, human review, report versioning and PDF/DOCX/XLSX download
with SHA-256 and snapshot immutability. Live LLM and visual/manual UI checks are
explicitly marked NOT RUN / NOT performed rather than claimed.