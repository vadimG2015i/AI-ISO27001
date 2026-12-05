# TASK 6.2.5 — Assessment Report Engine — Implementation Report

Status: **IMPLEMENTED (offline tests green; no live LLM run)**
Date: 2026-11-26
Scope: script/source implementation and tests only. No PDF/DOCX export.

## 1. Architecture

The report engine is a **read model** over data that is already persisted by the
semantic analysis engine (6.2.1), the Findings & Evidence engine (6.2.2) and the
provenance layer (6.2.4). It performs no LLM calls and invents no facts.

```
Automation Center (Streamlit)
  -> ui.assessment_reports.render_assessment_reports     (presentation only)
  -> AssessmentReportService                            (Service Layer)
       -> FindingsService (findings/evidence/history reads)
       -> SemanticAnalysisRun / Document / Finding / Evidence / EvidenceSourceLocation
       -> AuditLog (human review history + report generation audit)
  -> AssessmentReport (immutable snapshot row)
```

Design boundaries respected:

* No second findings/evidence/ISO-catalog/audit/RBAC mechanism.
* No LLM rewriting of facts; every statement is derived from stored rows.
* No compliance percentage without an approved method.
* No PDF/DOCX export (separate task).
* No new dependencies.

## 2. Domain model

`src/iso_assistant/reports/contracts.py` (Pydantic v2, `extra="forbid"`):

* `ReportStatus` (`FINAL`), `ReportType` (`ISO27001_ASSESSMENT`).
* Snapshot content: `AssessmentReportSnapshot` with
  `snapshot_version`, `report_type`, `report_title`, `standard_edition`,
  `profile_id`, `profile_version`, `generated_at`, `report_version`,
  `initiator_user_id`, `analysis_ids`, `document_ids`,
  `content_fingerprint`, and the six sections.
* Sections: `ExecutiveSummary`, `AssessmentScope`, `FindingsOverview`,
  `list[ReportFinding]`, `list[ReportEvidence]`, `ReportLimitations`.
* Read DTOs: `AssessmentReportView`, `AssessmentReportSummary`,
  `ReportSources`, `ReportScopeOptions`.
* Errors: `ReportIntegrityError`, `ReportNotFoundError`, `ReportSnapshotError`.

`ReportFinding` keeps analysis category and human review status as **separate**
fields and adds `has_evidence` / `human_reviewed` flags. `ReportEvidence`
carries `source_locations` and `source_available` (never fabricated).

## 3. Persistence

`AssessmentReport` (`assessment_reports` table) stores:

* `id` (report_id), `project_id` (FK, CASCADE), `supersedes_report_id` (self FK,
  SET NULL);
* `title`, `report_type`, `status`, `version`, `author_user_id`;
* `standard_edition`, `profile_id`, `profile_version`;
* `analysis_ids_json`, `document_ids_json` (scope for reproducibility);
* `snapshot_json`, `snapshot_version`, `content_fingerprint`;
* `created_at`.

Indexes: `(project_id, created_at)`, `(project_id, report_type)`,
`(supersedes_report_id)`. The table is created additively with
`checkfirst=True` in `db/connection.py`. No credentials or raw document text are
stored.

## 4. Service operations

`AssessmentReportService` (all revalidate the trusted context, check existing
permissions and enforce project access):

* `generate_report(...)` — one document, several documents, or all analyses.
* `generate_new_version(...)` — re-reads current data for the previous scope.
* `get_report(...)`, `list_reports(...)`, `get_report_sources(...)`.
* `list_scope_options(...)` — UI helper for selectable documents/analyses.

Generation is atomic with its audit row; the caller commits.

## 5. Report structure

* **A. Executive Summary** — project, scope, document/analysis/finding counts,
  category counts, human-review status counts, limitations, date/version. No
  compliance percentage.
* **B. Assessment Scope** — documents (type, extraction status, availability),
  analyses (profile/version/status/chunks/findings), standard edition, profile,
  available/unavailable sources, processing limitations.
* **C. Findings Overview** — category counts and human-review status counts,
  deliberately separate.
* **D. Detailed Findings** — id, category, title, description, justification,
  confidence, human review status, ISO requirements, document, evidence, source
  locations, review history.
* **E. Evidence Register** — evidence id, finding id, document, exact quote,
  chunk id, absolute offsets, page/paragraph/sheet/cell coordinates when
  available, source availability.
* **F. Limitations** — unparsable analyses, insufficient context, analysis
  warnings, missing evidence, unknown requirement refs, unavailable documents,
  non-SUCCESS extraction, missing provenance, pending human review.

## 6. Human Review semantics

The report states explicitly (first limitation item) that:

* `ACCEPTED` = a reviewer accepted the finding, **not** ISO conformity;
* `REJECTED` = a reviewer rejected the finding;
* `NEW` / `UNDER_REVIEW` are not confirmed results;
* `POTENTIAL_GAP` is not a proven non-conformity.

Category and status are never merged, and `human_reviewed` is true only for
`ACCEPTED`/`REJECTED`. Review history comes from the existing Audit Log.

## 7. Reproducibility and versioning

* `content_fingerprint` is SHA-256 over the canonical snapshot JSON with
  `generated_at` and the fingerprint removed.
* A new version is a **new row** with `version = max + 1` and
  `supersedes_report_id`; the previous `snapshot_json` is never rewritten.
* `list_reports` marks the highest version per report type as `is_latest`.
* The snapshot stores analysis/document/finding/evidence identifiers so the
  report remains traceable after source documents change.

## 8. Integrity checks

Before generation the service verifies:

1. requested documents/analyses belong to the project (`ReportIntegrityError`);
2. evidence rows belong to the project (`ReportIntegrityError`);
3. source locations reference project documents or NULL (`ReportIntegrityError`);
4. findings are read project-scoped through `FindingsService`;
5. unknown ISO requirement refs are reported as limitations (non-fatal);
6. missing evidence/documents are reported as limitations;
7. no cross-project data can enter the snapshot.

## 9. RBAC and Audit

* Create/generate/new version: `VIEW_PROJECT` + `RUN_ANALYSIS`.
* Read/list/sources/scope options: `VIEW_PROJECT`.
* Project isolation enforced by `require_project_access` and project-scoped
  queries; a report ID from another project raises `ReportNotFoundError`.
* Generation writes `AuditAction.ASSESSMENT_REPORT_GENERATED`
  (`AssessmentReport`, version/counts/fingerprint). Human decisions remain in
  the existing finding audit trail.
* No new roles.

## 10. UI

`ui/assessment_reports.py`, integrated as a new **Assessment Reports** view in
the existing Automation Center:

* List reports (version, latest, counts, author, date).
* Generate: title, scope (all analyses or selected documents), structure
  preview, then create.
* Report detail: metadata, fingerprint, sources/traceability, all six sections,
  evidence coordinates, and per-finding "Open finding" navigation that switches
  to Findings Review → Details.
* The UI opens a session and calls the service only; no direct SQL.

## 11. Migrations

Additive only: `assessment_reports` created with `checkfirst=True`; new
`ASSESSMENT_REPORT_GENERATED` audit action. No existing table/column changed.

## 12. Testing

New tests (30):

* `tests/unit/reports/test_report_snapshot_builder.py` (11) — all sections,
  category/status separation, human-review semantics, missing evidence,
  unknown requirement, missing document, analysis warnings, fingerprint
  reproducibility, source coordinates, strict schema.
* `tests/integration/services/test_assessment_report_service.py` (16) — single
  and multi-document generation, scope by document, get/list/sources,
  immutable versioning with changed status, reproducible content, audit,
  unknown requirement, missing evidence, foreign analysis/document/evidence/
  source location, project isolation, report/project ID substitution, RBAC,
  snapshot-version validation.
* `tests/integration/test_assessment_reports_ui.py` (3) — list, detail with
  coordinates, generation.

Commands and results:

```
pytest tests/unit/reports tests/integration/services/test_assessment_report_service.py tests/integration/test_assessment_reports_ui.py
-> 30 passed

pytest tests/unit/reports tests/unit/analysis tests/unit/services tests/unit/automation/tasks \
       tests/integration/analysis tests/integration/services \
       tests/integration/test_findings_review_ui.py tests/integration/test_assessment_reports_ui.py \
       tests/integration/automation/test_iso_document_processing_workflow.py \
       tests/unit/test_provenance_extraction.py
-> 335 passed
```

Static checks: `ruff check` clean on all new/changed files; `py_compile` OK.

Full-suite note: the working tree still contains unrelated pre-existing
failures (strict session revalidation, invalid PDF fixtures, helper bugs). No new
failures were introduced.

## 13. Live provider verification

Not performed. No LLM was contacted; the report engine does not call one.

## 14. Limitations

* Reports are only as complete as the stored analyses/findings/evidence.
* Scanned/image-only PDFs yield no provenance coordinates.
* `DocumentChunk` still has no page/section fields; coordinates come from
  `EvidenceSourceLocation`.
* No PDF/DOCX export in this task.
* Live LLM quality unverified.

## 15. Readiness for Export Engine

The snapshot is a stable, versioned, `extra="forbid"` Pydantic model with all
six sections and a traceability index (`ReportSources`). An Export Engine can
render `AssessmentReportSnapshot` to PDF/DOCX without touching the database or
re-deriving facts, and can cite `content_fingerprint` for reproducibility.