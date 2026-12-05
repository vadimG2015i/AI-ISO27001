# Task 7.2.1 + 7.2.2 — Passage Evidence and Immutable Snapshot Provenance

**Project:** AI-ISO27001  
**Milestone:** 7.2  
**Tasks:** 7.2.1, 7.2.2  
**Status:** Complete with documented limitations  
**Date:** 2026-11-28

## 1. Result

| Task | Result |
|---|---|
| 7.2.1 Passage-level evidence traceability | **PASS WITH LIMITATIONS** |
| 7.2.2 Immutable snapshot provenance | **PASS WITH LIMITATIONS** |
| Integration | **PASS WITH LIMITATIONS** |

The existing architecture was extended without a parallel report service,
snapshot store, export pipeline or duplicate evidence model. No database
migration was required because provenance is stored inside the existing
versioned snapshot JSON.

## 2. Architectural decisions

1. **One snapshot boundary.** Provenance is captured in
   `AssessmentReportService._generate()` after project-scoped data loading and
   before `ReportSnapshotBuilder.build()`.
2. **One report identity.** The report UUID is allocated before the snapshot is
   built and is stored both in `AssessmentReport.id` and in the new snapshot
   `report_id` field.
3. **Versioned payload.** New snapshots use `snapshot_version = "2.0.0"`.
   Existing `1.0.0` snapshots remain readable and are never rewritten.
4. **Version-aware fingerprint.** Legacy `1.0.0` canonicalization ignores the
   new fields, so old snapshots and old exports keep their original
   fingerprints.
5. **Immutable provenance.** Passage evidence, control links, passage rows and
   review status are copied into the snapshot at generation time. Renderers and
   exports never query live operational tables.
6. **Explicit inclusion policy.**
   - `ACCEPTED + CURRENT`: accepted current provenance.
   - `PROPOSED`: included and marked proposed.
   - `REJECTED`: excluded from the evidence register and retained in
     `excluded_provenance`.
   - `STALE` / `MISSING`: included with explicit source-integrity status.
   - `LEGACY_DOCUMENT`: included as document-level legacy evidence.
7. **No automatic compliance decision.** Evidence acceptance and control
   association remain human-reviewed traceability, not conformity verdicts.

## 3. Task 7.2.1 hardening

The existing passage evidence model and service were completed rather than
replaced:

- Added `PassageEvidenceRepository.get_passage_by_key_scoped()`.
- Added `PassageEvidenceRepository.list_for_documents()`.
- Added `PassageEvidenceRepository.list_links_for_evidence()`.
- Added `PassageEvidenceService.create_from_passage_key()`; the UI no longer
  trusts a non-existent `PassageView.id`.
- Added `PassageEvidenceService.source_status()` as a public read helper.
- Source status now includes `section_key` changes.
- `suggest_for_control()` now creates all suggestions and its audit row in one
  transaction.
- `create_from_passage(..., commit=False)` supports caller-owned transactions.

Legacy `Evidence`, `EvidenceSourceLocation` and `ControlEvidenceLink` remain
unchanged. Legacy document-level links are emitted as
`LEGACY_DOCUMENT` and are never presented as passage-verified evidence.

## 4. Task 7.2.2 implementation

### 4.1 Contracts

`src/iso_assistant/reports/contracts.py` adds:

- `ReportEvidenceType`;
- `ReportSourceIntegrity`;
- `ReportEvidenceReviewStatus`;
- `ReportPassageEvidenceProvenance`;
- `ReportControlProvenance`;
- optional snapshot fields `report_id`, `evidence_provenance` and
  `excluded_provenance`.

All models remain frozen and `extra="forbid"`.

### 4.2 Snapshot creation

`AssessmentReportService._generate()` now:

1. allocates `report_id`;
2. loads project-scoped passage evidence, links, passages, sections, documents
   and controls;
3. computes `CURRENT` / `STALE` / `MISSING` at generation time;
4. passes pure provenance lists to `ReportSnapshotBuilder.build()`;
5. persists the same `report_id` on the `AssessmentReport` row;
6. audits snapshot version and provenance counts.

### 4.3 Compatibility

`_parse_snapshot()` accepts `1.0.0` and `2.0.0` and rejects unknown versions.
Legacy snapshots parse with empty provenance and `report_id = None`.

### 4.4 Exports

PDF, DOCX and XLSX render the stored snapshot provenance:

- PDF section `E2. Passage Evidence Provenance`;
- DOCX section `E2. Passage Evidence Provenance`;
- XLSX sheet `Passage Provenance`;
- report UI section `E2. Passage Evidence Provenance`.

No renderer imports a repository or queries live evidence, passage or control
tables.

## 5. Files changed

### Source

- `src/iso_assistant/reports/contracts.py`
- `src/iso_assistant/services/assessment_report_service.py`
- `src/iso_assistant/services/passage_evidence_service.py`
- `src/iso_assistant/db/repository.py`
- `src/iso_assistant/reports/export_renderers.py`
- `ui/assessment_reports.py`
- `ui/document_workspace.py`

### Tests

- `tests/unit/reports/test_snapshot_provenance.py` (new)
- `tests/integration/services/test_snapshot_provenance_integration.py` (new)
- `tests/unit/test_passage_evidence_service.py`
- `tests/unit/reports/test_export_renderers.py`
- `tests/integration/test_e2e_assessment_pipeline.py`

### Documentation

- `docs/architecture/ASSESSMENT_SNAPSHOT_EXPORT_ARCHITECTURE.md`
- `docs/architecture/PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE_DESIGN.md`
- `docs/architecture/TASK_7_2_IMPLEMENTATION_PLAN.md`
- `docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md`
- this report
- appendices in `docs/reports/task_7_2_1_7_2_2/`

### Migrations

None. `SCHEMA_VERSION` remains `3`. No existing table was dropped, renamed or
rewritten.

## 6. Test commands and results

Environment: Windows, project `.venv`, `PYTHONPATH=src;.`.

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests\unit\reports\test_snapshot_provenance.py tests\integration\services\test_snapshot_provenance_integration.py -q` | 5 passed |
| `.\.venv\Scripts\python.exe -m pytest tests\unit\test_passage_evidence_service.py -q` | 9 passed |
| `.\.venv\Scripts\python.exe -m pytest tests\unit -q` | **1545 passed, 11 skipped in 148.42s** |
| `.\.venv\Scripts\python.exe -m pytest tests\integration -q` | **335 passed, 6 skipped, 1 warning in 357.33s** |
| `.\.venv\Scripts\python.exe -m ruff check <changed files>` | All checks passed |

The integration suite includes the E2E assessment pipeline, report export,
RBAC/security and UI tests. The single warning is an existing Pydantic
deprecation in `test_iso_workflow.py`, unrelated to these changes.

## 7. Security verification

- Report generation requires trusted context, `VIEW_PROJECT`,
  `RUN_ANALYSIS` and project access.
- Export requires trusted context, `VIEW_PROJECT`, `RUN_ANALYSIS` and project
  access.
- Passage evidence creation requires `RUN_ANALYSIS`; review and link changes
  require `REVIEW_GAP_ASSESSMENT`.
- `require_trusted_context()` revalidates the session and reloads role and
  project membership from the database.
- Snapshot provenance queries are project-scoped by `project_id` and document
  IDs.
- Cross-project passage and evidence lookups are rejected by the existing
  passage evidence tests and project-scoped report queries.
- Audit rows are written in the caller transaction for report generation,
  export, download, failure and passage evidence mutations.

## 8. Immutability verification

The integration test
`test_snapshot_embeds_passage_provenance_and_is_immutable` proves that:

1. a new snapshot embeds `CURRENT` provenance;
2. changing the operational passage text/hash does not change the old snapshot;
3. a new report version records `STALE`;
4. the old snapshot still returns `CURRENT` and the original quote.

No historical snapshot is backfilled or rewritten.

## 9. Legacy compatibility verification

The integration test
`test_legacy_snapshot_without_provenance_is_readable_and_exportable` proves that:

1. a `1.0.0` snapshot without the new fields parses;
2. `report_id` is `None` and provenance is empty;
3. the legacy fingerprint validates;
4. PDF export of the legacy snapshot succeeds.

## 10. Snapshot-only export verification

The integration test
`test_all_formats_use_same_snapshot_and_reexport_is_stable` proves that:

1. PDF, DOCX and XLSX artifacts have the same snapshot fingerprint;
2. all artifacts reference the same report version;
3. changing operational passage text after export does not change a re-export.

The renderer code contains no database access.

## 11. Known limitations

- Snapshot immutability is application-level; the database does not yet enforce
  it with a trigger or separate immutable table.
- Concurrent report generation can still compute the same version because there
  is no unique constraint on `(project_id, report_type, version)`.
- `section_id` is captured when the current section row can be resolved; the
  stable historical reference is `section_key`.
- Legacy snapshots are not backfilled with provenance.
- Passage suggestions remain lexical, not semantic.
- Page-level citation remains unavailable until extraction persists page
  metadata.
- Full document versioning is out of scope.

## 12. Git status

No commit, push, reset, checkout, clean, restore or stash was performed.

Default `git status --porcelain` entry count:

- Before: **195**
- After: **195**

The count is unchanged because the modified source and new report files are in
already untracked directories or were already modified in the working tree.
No user changes were overwritten.

## 13. Appendix index

All appendices are complete files, not snippets.

| Appendix | File |
|---|---|
| `SOURCE_01_CONTRACTS.py` | `src/iso_assistant/reports/contracts.py` |
| `SOURCE_02_ASSESSMENT_REPORT_SERVICE.py` | `src/iso_assistant/services/assessment_report_service.py` |
| `SOURCE_03_PASSAGE_EVIDENCE_SERVICE.py` | `src/iso_assistant/services/passage_evidence_service.py` |
| `SOURCE_04_REPOSITORY.py` | `src/iso_assistant/db/repository.py` |
| `SOURCE_05_EXPORT_RENDERERS.py` | `src/iso_assistant/reports/export_renderers.py` |
| `SOURCE_06_ASSESSMENT_REPORTS_UI.py` | `ui/assessment_reports.py` |
| `SOURCE_07_DOCUMENT_WORKSPACE_UI.py` | `ui/document_workspace.py` |
| `TEST_01_SNAPSHOT_PROVENANCE_UNIT.py` | `tests/unit/reports/test_snapshot_provenance.py` |
| `TEST_02_SNAPSHOT_PROVENANCE_INTEGRATION.py` | `tests/integration/services/test_snapshot_provenance_integration.py` |
| `TEST_03_PASSAGE_EVIDENCE_UNIT.py` | `tests/unit/test_passage_evidence_service.py` |
| `TEST_04_EXPORT_RENDERERS.py` | `tests/unit/reports/test_export_renderers.py` |
| `TEST_05_E2E_ASSESSMENT_PIPELINE.py` | `tests/integration/test_e2e_assessment_pipeline.py` |

The appendix files are in `docs/reports/task_7_2_1_7_2_2/`.

## 14. Final assessment

**Task 7.2.1:** PASS WITH LIMITATIONS — lifecycle, server-derived provenance,
control linking, review, integrity, RBAC, audit, UI and legacy separation are
implemented and tested.

**Task 7.2.2:** PASS WITH LIMITATIONS — versioned provenance, legacy
compatibility, immutability, snapshot-only exports and all three formats are
implemented and tested.

**Integration:** PASS WITH LIMITATIONS — full unit and integration suites pass;
remaining limits are database-level immutability, concurrent version uniqueness
and non-semantic suggestions.