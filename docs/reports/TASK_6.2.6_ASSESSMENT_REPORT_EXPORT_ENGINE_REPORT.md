# TASK 6.2.6 — Assessment Report Export Engine (PDF / DOCX / XLSX) — Implementation Report

Status: **IMPLEMENTED — PDF, DOCX and XLSX all implemented and tested**
Date: 2026-11-26
Scope: export of a stored `AssessmentReportSnapshot` only. No re-analysis, no LLM,
no PDF/DOCX visual review (structure/content verified programmatically).

## 1. Architecture

```
Assessment Reports UI (Streamlit)
  -> AssessmentReportExportService            (Service Layer: RBAC, integrity, audit)
       -> AssessmentReportService            (stored snapshot, project-scoped)
       -> Snapshot validation (Pydantic + fingerprint)
       -> Export Renderer (pure snapshot -> bytes)
            -> render_pdf / render_docx / render_xlsx
       -> Export Artifact Storage (settings.export_dir, atomic write)
       -> Audit Log
  -> AssessmentReportExport (metadata row; storage_path never exposed)
```

Layers are separate: the UI only selects a format and triggers the service; the
service validates and persists; renderers are pure functions of the snapshot;
storage writes atomically; audit records the operation.

## 2. Libraries used (already installed, nothing added)

| Format | Library | Version |
|---|---|---|
| PDF | reportlab (platypus, TTF) | 5.1.0 |
| DOCX | python-docx | 1.2.0 |
| XLSX | openpyxl | 3.1.5 |
| PDF verification (tests) | pypdf | 7.0.0 |

Unicode font: a local Unicode TTF is registered (`C:\Windows\Fonts\arial.ttf`
with bold `arialbd.ttf`; DejaVu/Liberation fallbacks). No font is downloaded.

## 3. Snapshot integrity

Before rendering, `AssessmentReportExportService._load_validated`:

1. loads the report row project-scoped (`ExportNotFoundError` otherwise);
2. parses `snapshot_json` with `AssessmentReportSnapshot` (`ReportSnapshotError`
   on corrupt JSON / unknown `snapshot_version`);
3. recomputes `ReportSnapshotBuilder.fingerprint(snapshot)` and compares it to
   both `snapshot.content_fingerprint` and the stored
   `AssessmentReport.content_fingerprint` (`ExportIntegrityError` on mismatch);
4. exports the exact selected `report_id`/version row.

No current findings are read, no statuses are refreshed, the snapshot is never
updated, and no LLM is called. Renderers are pure and leave the snapshot
unchanged (verified by test).

## 4. PDF renderer

`render_pdf(snapshot, report_id)` uses reportlab platypus:

* title page (project, report title, report ID, version, generated date,
  standard, profile/version, fingerprint);
* contents page;
* six sections A–F with headings/subheadings;
* `LongTable` with `repeatRows=1` so table headers repeat across pages;
* page numbers and footer on every page;
* `KeepTogether` for each detailed finding/evidence block;
* long quotes wrapped in `Paragraph` (no truncation);
* coordinates shown only when present, otherwise `fragment only`;
* Unicode/Cyrillic via the registered TTF.

## 5. DOCX renderer

`render_docx(snapshot, report_id)` uses python-docx:

* title page and real `Heading`/`Title` styles;
* automatic TOC field (`TOC \o "1-3" \h \z \u`);
* real `Table Grid` tables;
* bullet list for limitations;
* footer with page-number field;
* core properties (title, author, subject, fingerprint);
* editable output; the stored snapshot is untouched.

## 6. XLSX renderer

`render_xlsx(snapshot, report_id)` uses openpyxl with six sheets:
`Summary`, `Findings`, `Evidence`, `Requirements`, `Limitations`,
`Report Metadata`.

* Summary: project, report/version, date, standard, counts, category/status
  distributions, fingerprint.
* Findings: one row per finding (id, document, category, review status, title,
  description, justification, confidence, requirement refs, evidence count).
* Evidence: one row per evidence (id, finding, document, quote, chunk, offsets,
  page, section, sheet, cell, source available).
* Requirements: one row per finding→requirement reference (no new conclusions).
* Limitations: one row per limitation.
* Report Metadata: report/version/snapshot version/fingerprint/initiator/date.
* Frozen headers, auto-filter, column widths, text wrap, empty cells as blank.
* Formula-injection protection: any string starting with `=`, `+`, `-`, `@` is
  written with `data_type="s"` (text), never as a formula.

## 7. Storage

`AssessmentReportExport` (`assessment_report_exports`) stores `export_id`,
`project_id`, `report_id`, `report_version`, `format`, `filename`,
`storage_path` (internal), `size_bytes`, `mime_type`, `sha256`,
`snapshot_fingerprint`, `created_by`, `created_at`.

Files are written under `settings.export_dir` (new setting, default
`data/exports`) using an exclusive temp file + `os.fsync` + `os.replace`
(no partial artifacts). The filename is derived from server-side UUIDs only;
user input never influences the path. `storage_path` is never returned by the
service DTOs.

## 8. Service API

`AssessmentReportExportService`:

* `export_report(db, ctx, project_id, report_id, fmt)`;
* `re_export(db, ctx, project_id, export_id)` (same report version);
* `list_exports(db, ctx, project_id, report_id)`;
* `get_export(db, ctx, project_id, export_id)`;
* `get_export_download(db, ctx, project_id, export_id)` → `ExportDownload`
  (filename, mime, size, sha256, bytes).

All operations revalidate the trusted context and enforce project access.
Create/re-export require `VIEW_PROJECT` + `RUN_ANALYSIS`; read/list/download
require `VIEW_PROJECT`. `report_id`, `export_id` and `project_id` substitution
is rejected (`ExportNotFoundError` / `UnauthorizedActionError`). Download
verifies the stored SHA-256 before returning bytes.

## 9. RBAC and Audit

Existing RBAC only; no new roles. Audit actions added:
`ASSESSMENT_REPORT_EXPORTED`, `ASSESSMENT_REPORT_EXPORT_DOWNLOADED`,
`ASSESSMENT_REPORT_EXPORT_FAILED`. Records include user, project, report,
version, format, export ID (when created), result and snapshot fingerprint.

## 10. UI

`ui/assessment_reports.py` report detail now shows:

* PDF / DOCX / XLSX buttons (export the selected report version);
* success only after the artifact is committed;
* an export table (format, report version, size, SHA-256, fingerprint, date);
* a safe `st.download_button` per artifact (bytes come from the service);
* errors for access, generation, storage and expired session.

No business logic or direct file/DB access in Streamlit.

## 11. Tests

New tests (23):

* `tests/unit/reports/test_export_renderers.py` (8) — real PDF/DOCX/XLSX
  generation and parsing: six sections, Cyrillic, long quotes, missing
  coordinates, DOCX styles/tables/metadata, XLSX sheets/counts/requirements,
  formula injection, empty values, snapshot immutability.
* `tests/integration/services/test_assessment_report_export_service.py` (12) —
  real files for all formats, SHA-256/size, version binding, re-export,
  snapshot unchanged, audit, corrupt JSON, fingerprint mismatch, unknown
  snapshot version, storage write error (no artifact), download checksum
  mismatch, project isolation, ID substitution, RBAC.
* `tests/integration/test_assessment_reports_ui.py` (+1) — export button
  creates an artifact and a download button is offered.

Commands and results:

```
pytest tests/unit/reports tests/integration/services/test_assessment_report_export_service.py tests/integration/test_assessment_reports_ui.py
-> 35 passed

pytest tests/unit/reports tests/unit/analysis tests/unit/services tests/unit/automation/tasks \
       tests/integration/analysis tests/integration/services \
       tests/integration/test_findings_review_ui.py tests/integration/test_assessment_reports_ui.py \
       tests/integration/automation/test_iso_document_processing_workflow.py \
       tests/unit/test_provenance_extraction.py
-> 356 passed
```

Static checks: `ruff check` clean on all new/changed files; `py_compile` OK.

Full-suite note: unrelated pre-existing failures remain in the working tree
(strict session revalidation, invalid PDF fixtures, helper bugs). No new
failures were introduced.

## 12. Files

New:
`src/iso_assistant/reports/export_contracts.py`,
`src/iso_assistant/reports/export_renderers.py`,
`src/iso_assistant/services/assessment_report_export_service.py`,
`tests/unit/reports/test_export_renderers.py`,
`tests/integration/services/test_assessment_report_export_service.py`,
this report.

Modified:
`src/iso_assistant/db/models.py` (`AssessmentReportExport`),
`src/iso_assistant/db/connection.py` (additive migration),
`src/iso_assistant/config.py` (`export_dir`),
`src/iso_assistant/constants.py` (audit actions),
`src/iso_assistant/services/__init__.py`,
`ui/assessment_reports.py`,
`tests/integration/test_assessment_reports_ui.py`.

## 13. Limitations

* Visual/layout review was **not** performed; only structure and content were
  verified programmatically (PDF text extraction, DOCX paragraphs/tables,
  XLSX cells).
* PDF layout uses A4 portrait with equal-width table columns; very wide
  evidence tables wrap rather than truncate.
* DOCX TOC requires the reader to update fields (Word/LibreOffice).
* Binary files may differ in generator metadata/timestamps; content and
  fingerprint are stable.
* No PDF/A or digital signature.
* Live LLM quality remains unverified (export performs no LLM call).

## 14. Readiness for next stage

All three formats are implemented and tested from the same immutable snapshot.
The export artifacts are version-bound, checksum-verified and RBAC-protected,
so an auditor can receive PDF/DOCX/XLSX and still trace every statement to a
finding, evidence and source document via the report fingerprint and source
index.