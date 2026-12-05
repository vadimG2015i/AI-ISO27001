# Task 7.2.2-D Discovery Report

**Project:** AI-ISO27001  
**Milestone:** 7.2  
**Task:** 7.2.2-D — Assessment Snapshot and Export Architecture Discovery  
**Status:** Complete — discovery only  
**Date:** 2026-11-28

## 1. Summary

The existing Assessment Report engine already has a clean snapshot boundary.
`AssessmentReportService._generate()` loads project-scoped data and passes it to
the pure `ReportSnapshotBuilder.build()`. The resulting
`AssessmentReportSnapshot` is stored as immutable JSON on the report row.

All three export formats use that stored snapshot. PDF, DOCX and XLSX do not
read current findings, evidence, passages or controls. Re-export uses the same
report snapshot and is bound to the report version and snapshot fingerprint.

Passage-level evidence and control traceability exist from Task 7.2.1, but they
are not yet embedded in report snapshots. The current snapshot version is
`1.0.0`, and its evidence contract is finding-scoped only.

No source code, tests, migrations, database or runtime configuration was
changed. No commit, push or destructive Git command was performed.

## 2. Components investigated

| Area | Files and symbols |
|---|---|
| Report UI | `ui/automation_center.py:453-471`, `ui/assessment_reports.py:199-272`, `:401-478`, `:485-511` |
| Report service | `src/iso_assistant/services/assessment_report_service.py:76`, `:104-420`, `:423-605`, `:923-938` |
| Report contracts | `src/iso_assistant/reports/contracts.py:54-71`, `:222-251` |
| Report models | `src/iso_assistant/db/models.py:570-622`, `:625-664` |
| Export service | `src/iso_assistant/services/assessment_report_export_service.py:43-47`, `:61-87`, `:147-222`, `:225-252`, `:292-337` |
| Export contracts | `src/iso_assistant/reports/export_contracts.py:17-78` |
| Renderers | `src/iso_assistant/reports/export_renderers.py:1-6`, `:98`, `:399`, `:650` |
| Passage evidence models | `db/models.py:1325-1400`, `:1403-1521` |
| Passage evidence migration | `db/migrations.py:53`, `:236-349` |
| Passage evidence repository | `db/repository.py:287-427` |
| Passage evidence service | `services/passage_evidence_service.py:62-75`, `:147-753` |
| Document intelligence | `services/document_intelligence_service.py:138-165`, `:389-964` |
| Legacy evidence | `db/models.py:122-164`, `:486-567` |
| Security | `domain_config.py:40-185`, `:239-315`, `security/audit_logger.py:27-68` |
| Constants | `constants.py:79-130`, `:234-290` |
| Passage UI | `ui/document_workspace.py:264-393` |

## 3. Confirmed facts

### 3.1 Report lifecycle

1. The UI entry is Automation Center → Assessment Reports
   (`ui/automation_center.py:468-471`).
2. Generate is initiated by `ui/assessment_reports.py:245-257`.
3. The service entry is
   `AssessmentReportService.generate_report()` at
   `assessment_report_service.py:431-459`.
4. The actual snapshot assembly is
   `AssessmentReportService._generate()` at `:490-605`.
5. The snapshot payload is built by
   `ReportSnapshotBuilder.build()` at `:108-412`.
6. `generated_at` is assigned at `:529`; version at `:530-541`; row ID is
   generated at flush (`db/models.py:591`); status is `FINAL` at `:573`.
7. The report ID is not included in the snapshot payload.
8. The service flushes but does not commit; the UI commits at
   `ui/assessment_reports.py:257`.
9. `AuditLogger.log_action()` adds an audit row without committing
   (`security/audit_logger.py:31-68`).
10. Snapshot immutability is application-level: frozen Pydantic model and
    no service update path. There is no database trigger.
11. Snapshot version is stored in both the payload and the row
    (`contracts.py:233`, `db/models.py:617`).
12. `_parse_snapshot()` accepts only the exact current version
    (`assessment_report_service.py:923-938`).

### 3.2 Export flows

1. The report detail UI renders PDF, DOCX and XLSX buttons at
   `ui/assessment_reports.py:401-437`.
2. Each button calls
   `AssessmentReportExportService.export_report()` at `:420-422`.
3. `export_report()` validates the stored snapshot at
   `assessment_report_export_service.py:164-166`.
4. `_load_validated()` parses the snapshot and verifies two fingerprints at
   `:61-87`.
5. The renderer map is at `:43-47`; the selected renderer receives
   `(snapshot, row.id)` at `:172`.
6. `render_pdf`, `render_docx` and `render_xlsx` are pure snapshot functions
   (`export_renderers.py:98`, `:399`, `:650`).
7. The artifact stores report ID, report version, format, SHA-256 and snapshot
   fingerprint (`db/models.py:625-664`).
8. Download verifies the artifact SHA-256 at
   `assessment_report_export_service.py:304-314`.

**Explicit conclusion:** PDF, DOCX and XLSX use the same immutable stored
snapshot. No export path bypasses the snapshot or reads live evidence,
passage or control tables.

### 3.3 Passage evidence state

1. `PassageEvidence` and `PassageEvidenceControlLink` exist and are migrated as
   schema version 3 (`db/models.py:1403-1521`,
   `db/migrations.py:236-349`).
2. `PassageEvidenceRepository` and `PassageEvidenceService` exist
   (`db/repository.py:287-427`,
   `services/passage_evidence_service.py`).
3. Source status is computed as CURRENT, STALE or MISSING at
   `passage_evidence_service.py:188-201`.
4. Creation derives offsets, hash and quote from a project-scoped stored
   passage; caller-supplied provenance is not accepted
   (`passage_evidence_service.py:315-444`).
5. Review requires `REVIEW_GAP_ASSESSMENT`
   (`passage_evidence_service.py:520-575`).
6. Control association review/removal requires
   `REVIEW_GAP_ASSESSMENT` (`:577-658`).
7. Legacy `ControlEvidenceLink.evidence_id` is a document FK, not an evidence
   FK (`db/models.py:141`).
8. Legacy `Evidence.finding_id` is non-null (`db/models.py:503-505`).
9. Passage evidence is not embedded in report snapshots. This is explicitly
   documented as a limitation in
   `docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md:151-165`.

### 3.4 Security

1. Report generation requires trusted context, `VIEW_PROJECT`,
   `RUN_ANALYSIS` and project access
   (`assessment_report_service.py:441-444`).
2. Export requires trusted context, `VIEW_PROJECT`, `RUN_ANALYSIS` and project
   access (`assessment_report_export_service.py:154-157`).
3. `require_trusted_context()` revalidates the session and reloads role and
   project membership from the database
   (`domain_config.py:151-185`, `:293-315`).
4. Report and export lookups are project-scoped.
5. Passage evidence operations enforce project access and use project-scoped
   passage/evidence queries.
6. Audit actions exist for report generation/export/download/failure and for
   passage evidence creation, suggestion, review and control association
   (`constants.py:243-246`, `:285-290`).

## 4. Gaps and risks

### Confirmed gaps

1. **No passage provenance in snapshot.** The snapshot contract has no
   passage/control provenance and `ReportEvidence` requires `finding_id`.
2. **No report ID in snapshot.** The ID exists only on the row and is passed
   separately to renderers.
3. **Exact-version reader.** `_parse_snapshot()` rejects older and newer
   versions; a version bump requires a legacy reader.
4. **Fingerprint compatibility risk.** Adding fields to the snapshot model
   changes canonical dumps for old snapshots unless fingerprinting is
   version-aware.
5. **No database-level snapshot immutability.** Direct SQL can mutate
   `snapshot_json`; the application does not.
6. **Caller-owned transaction.** The report service flushes but does not
   commit; there is no explicit lock or version uniqueness constraint.
7. **No section ID on passage evidence.** Only `section_key` is stored.
8. **Passage UI defect.** `ui/document_workspace.py:304-323` uses
   `passage.id`, but `PassageView` has no `id`
   (`document_intelligence_service.py:138-150`).
9. **Suggestion transaction scope.** `suggest_for_control()` calls a
   committing `create_from_passage()` per item and then commits again
   (`passage_evidence_service.py:487-513`).

### Risks if 7.2.2 is implemented naively

- Bumping `SNAPSHOT_VERSION` without a legacy reader makes existing reports
  unreadable.
- Adding fields without version-aware fingerprints breaks existing exports.
- Reading live passage/control data in renderers would break immutability.
- Reusing `ReportEvidence` for passage evidence would force a fake
  `finding_id`.
- Rewriting old snapshots would violate the immutability contract.

### Recommendations

1. Add a `2.0.0` snapshot contract with optional legacy fields.
2. Add a `1.0.0` legacy reader and version-aware fingerprint.
3. Capture provenance in `AssessmentReportService._generate()` before the pure
   builder call.
4. Keep renderers snapshot-only.
5. Fix the 7.2.1 UI passage selection and suggestion transaction issues before
   relying on the UI for provenance creation.
6. Do not rewrite existing snapshots.

## 5. Exact provenance formation boundary

Provenance must be formed in:

```text
src/iso_assistant/services/assessment_report_service.py
  AssessmentReportService._generate()
    after: _resolve_analyses / _resolve_documents / _load_findings /
           _load_evidence_and_history / _load_documents / _load_results /
           risk query
    before: ReportSnapshotBuilder.build(...) at line 544
```

The builder must remain pure. The service or a dedicated project-scoped
read-model helper owns all database access.

## 6. Files changed by this discovery task

Created:

- `docs/architecture/ASSESSMENT_SNAPSHOT_EXPORT_ARCHITECTURE.md`
- `docs/architecture/PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE_DESIGN.md`
- `docs/architecture/TASK_7_2_IMPLEMENTATION_PLAN.md`
- `docs/reports/TASK_7_2_2_D_DISCOVERY_REPORT.md`

No Python source, test, migration, database, dependency or runtime
configuration file was changed.

## 7. Git status

No commit, push, reset, checkout, clean, restore or stash was performed.

Default `git status --porcelain` entry count:

- Before: **195**
- After: **195**

The count is unchanged because `docs/architecture/` and `docs/reports/` are
already untracked directories; the four new documents are inside those
directories. The new files are listed in section 6.

## 8. Next step

Use this report and the three architecture documents as the basis for a single
implementation task covering Task 7.2.1 hardening and Task 7.2.2 immutable
snapshot provenance. Do not begin implementation automatically from this
discovery task.