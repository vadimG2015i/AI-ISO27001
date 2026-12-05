# Assessment Snapshot and Export Architecture

**Project:** AI-ISO27001  
**Milestone:** 7.2  
**Task:** 7.2.2-D  
**Status:** Discovery only — no source changes  
**Date:** 2026-11-28

This document records the actual Assessment Report and export architecture found
in the repository. It distinguishes confirmed code facts from recommendations.
Line numbers refer to the working tree at the time of discovery.

---

## 1. Confirmed lifecycle

### 1.1 UI entry point

The report UI is reached from the Automation Center:

- `ui/automation_center.py:453-471` defines the view selector and dispatches
  `Assessment Reports` to `render_assessment_reports`.
- `ui/assessment_reports.py:485-511` renders List, Generate and Report detail
  views.
- `ui/assessment_reports.py:199-272` implements Generate.
- The Generate button is at `ui/assessment_reports.py:245`.
- The service call is at `ui/assessment_reports.py:250-256`.
- The UI owns the commit at `ui/assessment_reports.py:257`.

There is no API route or CLI path for report generation in the inspected code;
the UI is the initiating operation.

### 1.2 Service and models

The report service is `AssessmentReportService`
(`src/iso_assistant/services/assessment_report_service.py:423`).

Entry points:

- `generate_report()` at `:431-459`.
- `generate_new_version()` at `:462-487`.
- `_generate()` at `:490-605`.

The main persistence model is `AssessmentReport`
(`src/iso_assistant/db/models.py:570-622`). Export artifacts use
`AssessmentReportExport` (`:625-664`).

Source data is read from existing models:

- `Document` (`db/models.py:72-97`).
- `Finding` (`db/models.py:422-483`).
- `Evidence` (`db/models.py:486-526`).
- `EvidenceSourceLocation` (`db/models.py:529-567`).
- `SemanticAnalysisRun` and analysis results.
- `Risk` (`db/models.py:667` onward).
- `AuditLog` for finding review history.

Passage-level models exist but are not yet read by the report builder:

- `DocumentSection` (`db/models.py:1325-1360`).
- `DocumentPassage` (`db/models.py:1363-1400`).
- `PassageEvidence` (`db/models.py:1403-1471`).
- `PassageEvidenceControlLink` (`db/models.py:1474-1521`).

### 1.3 Snapshot payload formation

`ReportSnapshotBuilder` is a pure builder:
`src/iso_assistant/services/assessment_report_service.py:104-420`.

- `build()` starts at `:108`.
- The snapshot object is constructed at `:364-409`.
- The fingerprint is added at `:410-412`.
- `fingerprint()` is at `:414-420`.
- `SNAPSHOT_VERSION = "1.0.0"` is at `:76`.

The builder receives already-loaded lists and dictionaries. It does not query
the database itself. The service loads data before calling it:

- analyses: `_resolve_analyses()` at `:737-772`.
- documents: `_resolve_documents()` at `:775-788`.
- findings: `_load_findings()` at `:791-803`.
- evidence, source locations and review history:
  `_load_evidence_and_history()` at `:806-866`.
- document metadata: `_load_documents()` at `:869` onward.
- analysis results: `_load_results()` at `:878` onward.
- risks: direct query at `:522-527`.

### 1.4 ID, version, timestamp and status assignment

- `generated_at` is assigned at `:529`.
- Report version is calculated from the latest row of the same report type at
  `:530-539`.
- `supersedes_report_id` is set at `:540-541`.
- The snapshot is built at `:544-566`.
- The `AssessmentReport` row is created at `:568-584`.
- The database-generated `id` is assigned by the model default at
  `db/models.py:591` when the row is flushed.
- Status is set to `ReportStatus.FINAL.value` at `:573`.
- The row is flushed at `:586`; the audit row is added at `:588-603`; the
  service flushes again at `:604`.

**Confirmed consequence:** the report ID is not part of the snapshot payload.
The snapshot contains `report_version`, `generated_at`, `initiator_user_id` and
scope identifiers, but not `report_id`. The report ID is available only on the
`AssessmentReport` row and is passed separately to renderers as `report_id`.

### 1.5 Transaction boundary

`AssessmentReportService` does not commit. It flushes the report and audit rows
and returns a view. The UI commits at `ui/assessment_reports.py:257`.

`AuditLogger.log_action()` also does not commit; it only adds the audit row to
the caller's transaction (`src/iso_assistant/security/audit_logger.py:31-68`).

There is no explicit `BEGIN`, lock or isolation-level declaration in the report
service. Consistency relies on the caller's SQLAlchemy session transaction and
the UI's commit. Concurrent report generation can both compute the same version
because there is no unique constraint on `(project_id, report_type, version)`.

### 1.6 Immutability

Application-level immutability is provided by:

- `AssessmentReportSnapshot` is frozen and forbids extra fields
  (`reports/contracts.py:222-251`).
- `snapshot_json` is stored as text (`db/models.py:615-618`).
- A new version is a new row (`db/models.py:570-582`).
- The snapshot is never rewritten by the report or export services.

There is no database trigger or constraint that prevents direct SQL updates to
`snapshot_json`. Immutability is therefore an application invariant, not a
database-enforced invariant.

### 1.7 Versioning and compatibility

- Snapshot version field: `reports/contracts.py:233`.
- Database snapshot version column: `db/models.py:617`.
- Current constant: `assessment_report_service.py:76`.
- Read validation: `_parse_snapshot()` at `:923-938`.

`_parse_snapshot()` currently accepts only the exact current
`SNAPSHOT_VERSION`. It rejects both older and newer versions. Existing tests
cover unknown-version rejection and backward-compatible optional fields
(`tests/integration/services/test_assessment_report_service.py:369-412`).

**Compatibility consequence:** simply bumping `SNAPSHOT_VERSION` will make all
existing `1.0.0` snapshots unreadable unless a legacy reader is added.

---

## 2. Export architecture

### 2.1 Initiation

The report detail view renders three export buttons at
`ui/assessment_reports.py:401-437`.

Each button calls:

```python
AssessmentReportExportService.export_report(
    db, trusted.context, project.id, report.report_id, fmt
)
```

at `ui/assessment_reports.py:420-422`, then commits at `:423`.

Downloads are rendered from stored artifacts at `:458-478`.

### 2.2 Service and data source

`AssessmentReportExportService` is at
`src/iso_assistant/services/assessment_report_export_service.py:54`.

`export_report()` is at `:147-222`.

The export service does **not** read current findings, evidence, passages or
controls. It calls `_load_validated()` at `:164-166`.

`_load_validated()` at `:61-87`:

1. Loads the `AssessmentReport` row scoped to the project.
2. Parses the stored snapshot with `AssessmentReportService._parse_snapshot()`.
3. Recomputes the snapshot fingerprint.
4. Compares the recomputed fingerprint with the snapshot fingerprint.
5. Compares the row fingerprint with the snapshot fingerprint.
6. Refuses export on any mismatch.

The renderer is selected from `_RENDERERS` at `:43-47` and called with the
stored snapshot and report ID at `:172`.

### 2.3 Format-specific flows

| Format | Renderer | Input | Output |
|---|---|---|---|
| PDF | `render_pdf()` at `reports/export_renderers.py:98` | `AssessmentReportSnapshot`, optional report ID | PDF bytes |
| DOCX | `render_docx()` at `:399` | `AssessmentReportSnapshot`, optional report ID | DOCX bytes |
| XLSX | `render_xlsx()` at `:650` | `AssessmentReportSnapshot`, optional report ID | XLSX bytes |

All three renderers are pure functions of the snapshot. The module states this
at `reports/export_renderers.py:1-6`. No renderer imports a repository, service
or database session.

### 2.4 Artifact binding

The export artifact is written atomically at
`assessment_report_export_service.py:126-140` and persisted at `:178-192`.

`AssessmentReportExport` stores:

- `report_id` and `report_version` (`db/models.py:644-650`).
- `format`, `filename`, `storage_path`, `size_bytes`, `mime_type`.
- `sha256` of the rendered bytes.
- `snapshot_fingerprint` (`db/models.py:652-658`).

The audit entry records report ID, report version, format, SHA-256 and snapshot
fingerprint at `:194-208`.

Download re-reads the artifact and verifies its SHA-256 at `:304-314`.

### 2.5 Do all formats use one immutable snapshot?

**Confirmed yes.** PDF, DOCX and XLSX all receive the same validated
`AssessmentReportSnapshot` object from `_load_validated()`. They do not
re-read live tables. Re-export calls `export_report()` again for the same report
row (`:225-252`), so it uses the same stored snapshot unless the snapshot row
itself was changed.

### 2.6 Can later Evidence, Passage or Control changes alter a re-export?

No, not through the current export path. The export path never queries those
tables. A later change to `Evidence`, `DocumentPassage`, `PassageEvidence` or
`ControlEvidenceLink` cannot alter an existing snapshot or a re-export.

The only ways to change exported content are:

1. Direct mutation of `assessment_reports.snapshot_json` outside the service.
2. Recomputing and replacing the stored fingerprint to match mutated content.
3. Generating a new report version.

The first two are application-integrity violations, not normal workflows.

---

## 3. Security and access boundaries

### 3.1 Report generation and reads

`generate_report()` requires:

- trusted session-bound context;
- `VIEW_PROJECT`;
- `RUN_ANALYSIS`;
- project access.

See `assessment_report_service.py:441-444`.

`get_report()`, `list_reports()` and `get_report_sources()` require
`VIEW_PROJECT` and project access (`:653-730`).

### 3.2 Export and download

`export_report()` requires trusted context, `VIEW_PROJECT`,
`RUN_ANALYSIS` and project access (`assessment_report_export_service.py:154-157`).

`list_exports()`, `get_export()` and `get_export_download()` require
`VIEW_PROJECT` and project access (`:255-330`).

Report and export lookups are project-scoped (`:65-72`, `:347-359`).

### 3.3 Trusted context

`require_trusted_context()` revalidates the session against the database and
returns a fresh `UserContext` (`src/iso_assistant/domain_config.py:151-185`).
Roles and project memberships are reloaded from the database at `:293-315`.

### 3.4 Audit

Report generation, export, download and export failure are audited with
`ASSESSMENT_REPORT_GENERATED`, `ASSESSMENT_REPORT_EXPORTED`,
`ASSESSMENT_REPORT_EXPORT_DOWNLOADED` and
`ASSESSMENT_REPORT_EXPORT_FAILED` (`constants.py:243-246`).

Audit writes share the caller's transaction (`audit_logger.py:10-14`).

### 3.5 Input substitution protection

The report and export services do not accept caller-supplied evidence,
passage or control identifiers for snapshot construction. They resolve data
from project-scoped queries. Report and export IDs are checked against the
project before use.

---

## 4. Gaps and risks relevant to 7.2.2

1. **No report ID in snapshot.** The snapshot cannot independently identify the
   report row without external metadata.
2. **No passage provenance in snapshot.** `ReportEvidence` requires a
   `finding_id` (`contracts.py:54-71`), so passage evidence with a nullable
   finding cannot be represented without a new contract.
3. **Exact-version parser.** `_parse_snapshot()` rejects old and future
   versions. A version bump requires a compatibility reader.
4. **Fingerprint canonicalization.** Adding fields to the snapshot model can
   change the canonical dump of legacy snapshots. Fingerprinting must become
   version-aware or legacy snapshots will fail export validation.
5. **No database-level immutability.** `snapshot_json` can be changed by direct
   SQL. The application never does so.
6. **Caller-owned transaction.** The service flushes but does not commit; the
   UI commits. There is no explicit lock or version-uniqueness constraint.
7. **No section ID on passage evidence.** `PassageEvidence` stores
   `section_key` but not `DocumentSection.id`; a snapshot can capture a section
   ID only by a live lookup at generation time.
8. **Passage UI defect.** `ui/document_workspace.py:304-323` uses
   `passage.id`, but `DocumentIntelligenceService.list_passages()` returns
   `PassageView`, which has no `id` field
   (`document_intelligence_service.py:138-150`). This is a discovery finding,
   not fixed here.

---

## 5. Recommended boundary for provenance capture

Provenance must be captured inside `AssessmentReportService._generate()` after
the existing project-scoped data loads and before
`ReportSnapshotBuilder.build()` is called at
`assessment_report_service.py:544`.

The capture should be a pure read-model assembly step:

```text
AssessmentReportService._generate()
  -> resolve analyses/documents/findings/evidence/risks
  -> load passage evidence and control links (project-scoped)
  -> build ReportSnapshotBuilder input
  -> ReportSnapshotBuilder.build()
  -> AssessmentReport row + audit
```

The snapshot builder should remain pure. Database access belongs in the service
or a dedicated read-model helper, not in `ReportSnapshotBuilder` or renderers.

---

## 6. Acceptance-relevant conclusions

- The exact snapshot formation point is
  `AssessmentReportService._generate()` at
  `src/iso_assistant/services/assessment_report_service.py:490-605`, with the
  payload assembled by `ReportSnapshotBuilder.build()` at `:108-412`.
- All three exports use the stored snapshot through
  `AssessmentReportExportService._load_validated()`.
- No export path bypasses the snapshot.
- Existing snapshots are immutable at the application level and remain readable
  only while the reader accepts their exact version.
- A new provenance schema must preserve legacy `1.0.0` snapshots and must not
  recompute their fingerprints with new fields.

## 7. Implemented in Task 7.2.2

The following changes were made after the discovery pass:

- `SNAPSHOT_VERSION` is now `2.0.0`; `1.0.0` remains supported.
- `AssessmentReportSnapshot` has optional `report_id`, `evidence_provenance`
  and `excluded_provenance` fields.
- `AssessmentReportService._generate()` allocates the report ID before build,
  loads project-scoped passage and legacy document provenance, and passes it to
  the pure builder.
- Fingerprinting is version-aware: legacy `1.0.0` canonicalization ignores the
  new fields, so old snapshots and exports keep their original fingerprints.
- PDF, DOCX and XLSX render a provenance section from the stored snapshot.
- The report UI shows the same provenance and source-integrity labels.
- No renderer reads live evidence, passage or control tables.