# TASK 7.3.1 — Evidence-Based ISO 27001 Compliance Assessment Engine

**Status:** PASS WITH LIMITATIONS  
**Branch:** `feature/document-ingestion`  
**Baseline HEAD:** `6616788`  
**Final Git status entries:** 199 (no commit, no push, no destructive Git operation)

## 1. Summary

Implemented a deterministic, evidence-first control assessment path:

`Document → Passage → PassageEvidence → ControlLink → ComplianceAssessment → AssessmentSnapshot → ReportSnapshot → PDF/DOCX/XLSX`

The implementation reuses the existing `GapAssessment`, `Finding`, `PassageEvidence`, `AssessmentReport` and RBAC/audit infrastructure. It adds one coordinating service and one immutable snapshot model. It does not create a second evidence, findings or report system.

Key safety properties:

- Only accepted, current passage evidence with an accepted control link can support a positive/negative conformity decision.
- `PROPOSED`, `REJECTED`, `STALE`, `MISSING` and legacy document links are never presented as accepted passage-level evidence.
- Missing information is `INFORMATION_ABSENT` / `INSUFFICIENT_EVIDENCE`, never automatic `NON_COMPLIANT`.
- `COMPLIANT`, `PARTIALLY_COMPLIANT` and `NON_COMPLIANT` require human approval.
- `NOT_APPLICABLE` requires a verified SoA exclusion.
- Assessment snapshots are immutable and versioned; approval creates a new version.
- Report snapshots embed assessment state and remain the only export source.

## 2. Mandatory architecture review

### Already present

- `ComplianceStatus` in `src/iso_assistant/constants.py` with all required values.
- `GapAssessment`, `Finding`, `StatementOfApplicabilityItem`, `PassageEvidence`, `PassageEvidenceControlLink`, `AssessmentReport`.
- `GapAnalysisService`, `FindingsService`, `PassageEvidenceService`, `AssessmentReportService`.
- RBAC via `UserContext`, `require_trusted_context`, `Permission`.
- Audit via `AuditLogger`.
- Report snapshot versioning and snapshot-only PDF/DOCX/XLSX renderers.
- Schema version 3 with migrations 1–3.

### Real problems found

- `PassageEvidenceService._associate()` marked manual associations `ACCEPTED` for any user with `RUN_ANALYSIS`, including an Analyst.
- `review_evidence()` / `review_link()` did not revalidate source integrity before acceptance.
- `GapAnalysisService` substituted all available document IDs when AI returned no evidence references.
- AI quote was not checked against source text.
- Evidence fingerprint ignored passage evidence and source integrity.
- No immutable control assessment history existed.
- Report snapshot did not contain control assessment state.
- Prompt delimiter neutralization was incomplete.

### Changes made

- Added `ComplianceAssessmentService`.
- Added immutable `AssessmentSnapshot` + migration 4.
- Fixed passage evidence RBAC and source-integrity checks.
- Extended fingerprint and metrics.
- Removed AI fallback to all document IDs; added quote validation.
- Added assessment snapshots to report snapshot v3 and exports.
- Integrated assessment UI into the existing document workspace and report detail.
- Added unit, integration, security and E2E tests.
- Updated Milestone 7 architecture documents.

## 3. Files changed or created

### Source

- `src/iso_assistant/services/compliance_assessment_service.py` (new)
- `src/iso_assistant/services/passage_evidence_service.py`
- `src/iso_assistant/services/gap_analysis.py`
- `src/iso_assistant/services/assessment_report_service.py`
- `src/iso_assistant/reports/contracts.py`
- `src/iso_assistant/reports/export_renderers.py`
- `src/iso_assistant/db/models.py`
- `src/iso_assistant/db/migrations.py`
- `ui/document_workspace.py`
- `ui/assessment_reports.py`

### Tests

- `tests/unit/services/test_compliance_assessment_service.py` (new)
- `tests/integration/services/test_compliance_assessment_report_integration.py` (new)
- `tests/integration/test_compliance_assessment_e2e.py` (new)
- `tests/unit/test_passage_evidence_service.py`
- `tests/unit/test_gap_analysis_service.py`
- `tests/unit/reports/test_export_renderers.py`
- `tests/integration/test_e2e_assessment_pipeline.py`

### Documentation

- `docs/architecture/MILESTONE_7_TARGET_ARCHITECTURE.md`
- `docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md`
- `docs/reports/TASK_7_3_1_COMPLIANCE_ASSESSMENT_ENGINE.md`
- Appendices listed in section 12.

## 4. New model and migration

`AssessmentSnapshot` / `assessment_snapshots`:

- project/control
- `snapshot_version`
- `schema_version`
- `algorithm_version`
- status/rationale
- evidence fingerprint/provenance
- finding ids
- criteria provenance
- approval state
- `supersedes_snapshot_id`

Unique constraint:

`(project_id, control_id, snapshot_version)`

Migration 4 is additive, idempotent and registered in `MIGRATIONS`. `SCHEMA_VERSION` is now 4. Existing data is untouched.

Immutability is enforced by ORM `before_update` / `before_delete` guards and by service design: reassessment and approval insert a new row.

## 5. Assessment algorithm

1. Require `RUN_ANALYSIS`, trusted context and project access.
2. Load passage evidence + control links for the project/control.
3. Load the current passage and compute source status.
4. Accept evidence only when:
   - evidence status is `ACCEPTED`;
   - link status is `ACCEPTED`;
   - source status is `CURRENT`;
   - passage content hash, offsets and quote match.
5. Load legacy document links separately.
6. Load existing findings whose `requirement_refs` contain the control.
7. Derive status:
   - accepted current evidence + accepted finding → `NON_COMPLIANT` draft;
   - accepted current evidence only → `PARTIALLY_COMPLIANT` draft;
   - evidence present but not accepted/current → `INSUFFICIENT_EVIDENCE`;
   - no evidence → `INFORMATION_ABSENT`.
8. Compute deterministic fingerprint.
9. Insert immutable snapshot `PENDING_HUMAN`.
10. Update current `GapAssessment` as `UNDER_REVIEW` for UI compatibility.
11. Audit the run.

The criteria source is explicitly marked `INTERNAL_NON_NORMATIVE_HEURISTIC`; no official ISO normative criteria are fabricated.

## 6. Evidence validation and RBAC fixes

- Analyst-created manual control links remain `PROPOSED` and have no `reviewed_by`.
- A user with `REVIEW_GAP_ASSESSMENT` may create an accepted manual link.
- Evidence acceptance requires `REVIEW_GAP_ASSESSMENT` and `CURRENT` source.
- Link acceptance requires accepted evidence and `CURRENT` source.
- Assessment approval requires `APPROVE_GAP_ASSESSMENT`.
- Cross-project access fails closed through `require_project_access`.
- Client-supplied reviewer/project identifiers are not trusted.

## 7. AI safeguards

- No automatic substitution of all document IDs when AI returns no references.
- AI references filtered to project-scoped verified documents.
- AI quote must exist in source text; otherwise status becomes `Insufficient Evidence`.
- Delimiter neutralization added for untrusted document text.
- AI remains a draft; final approval requires human permission.
- No chain-of-thought is requested by the new assessment path; rationale is factual and reviewable.

## 8. Reassessment and stale detection

Fingerprint includes passage evidence IDs, content hashes, evidence/link statuses, source integrity, legacy links, finding IDs/status, algorithm and criteria version. It is deterministic and excludes timestamps.

A changed source produces a different fingerprint. `AssessmentSnapshotView.is_stale` reports this at read time. Reassessment inserts a new snapshot and links `supersedes_snapshot_id`.

## 9. Report/export integration

- Report snapshot version is now `3.0.0`.
- Versions `1.0.0` and `2.0.0` remain readable.
- `AssessmentReportSnapshot.assessment_snapshots` embeds the latest assessment snapshot per control.
- PDF adds section `E3. Control Assessments`.
- DOCX adds section `E3. Control Assessments`.
- XLSX adds sheet `Control Assessments`.
- Export still uses only the stored report snapshot and validates its fingerprint.

## 10. UI

Document workspace now includes:

- control selector;
- current status/rationale;
- accepted/stale/missing evidence counts;
- approval state;
- history;
- run assessment;
- approve/reject for authorized users.

Report detail now displays embedded control assessments.

## 11. Testing

Commands executed with `$env:PYTHONPATH="src;."`.

### Targeted 7.3.1 tests

`python -m pytest tests/unit/services/test_compliance_assessment_service.py tests/integration/services/test_compliance_assessment_report_integration.py tests/integration/test_compliance_assessment_e2e.py tests/unit/test_passage_evidence_service.py -q`

Result: `20 passed in 4.75s`.

### Passage/report regression subset

`python -m pytest tests/unit/test_passage_evidence_service.py tests/integration/services/test_passage_evidence_service.py tests/unit/services/test_compliance_assessment_service.py tests/integration/services/test_compliance_assessment_report_integration.py tests/integration/test_compliance_assessment_e2e.py tests/unit/reports/test_snapshot_provenance.py tests/integration/services/test_snapshot_provenance_integration.py -q`

Result: `27 passed in 6.33s` after the intended RBAC expectation change.

### Unit suite (environment-blocked modules excluded)

`python -m pytest tests/unit -q --ignore=...`  
Excluded: missing `httpx`, missing `streamlit`, missing docs harness modules.

Result: `1402 passed, 11 skipped in 86.71s`.

### Integration suite (environment-blocked UI/browser modules excluded)

`python -m pytest tests/integration -q --ignore=tests/integration/llm_live --ignore=tests/integration/browser --ignore=...UI suites...`

Result: `281 passed, 2 skipped, 1 warning in 114.48s`.

### Ruff

`ruff` / `python -m ruff` is not installed in this environment. Ruff could not be executed.

### Full suite limitation

The full suite cannot be collected in this environment because `httpx`, `streamlit` and some docs harness modules are absent. No PASS is claimed for the full suite.

## 12. Appendices

Full source/test contents:

- `docs/reports/task_7_3_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md`
- `docs/reports/task_7_3_1/PASSAGE_EVIDENCE_SERVICE_SOURCE.md`
- `docs/reports/task_7_3_1/GAP_ANALYSIS_SERVICE_SOURCE.md`
- `docs/reports/task_7_3_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md`
- `docs/reports/task_7_3_1/REPORT_CONTRACTS_SOURCE.md`
- `docs/reports/task_7_3_1/EXPORT_RENDERERS_SOURCE.md`
- `docs/reports/task_7_3_1/DB_MODELS_SOURCE.md`
- `docs/reports/task_7_3_1/DB_MIGRATIONS_SOURCE.md`
- `docs/reports/task_7_3_1/UI_DOCUMENT_WORKSPACE_SOURCE.md`
- `docs/reports/task_7_3_1/UI_ASSESSMENT_REPORTS_SOURCE.md`
- `docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md`
- `docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md`
- `docs/reports/task_7_3_1/TEST_COMPLIANCE_ASSESSMENT_E2E.md`
- `docs/reports/task_7_3_1/TEST_PASSAGE_EVIDENCE_UNIT.md`
- `docs/reports/task_7_3_1/TEST_GAP_ANALYSIS_UNIT.md`

## 13. Known limitations

- Full suite and Ruff not runnable due missing environment packages.
- Browser/UI tests not runnable because `streamlit` is absent.
- Internal assessment heuristic is non-normative; it does not replace an approved ISO criteria set.
- `NON_COMPLIANT` remains a draft indicator until human approval.
- No automatic event-driven reassessment; stale detection is performed at read/assessment time.
- Legacy document links remain readable but are not promoted to passage evidence.

## 14. Git safety

- No `git commit`.
- No `git push`.
- No reset/checkout/clean/restore/stash.
- No branch change.
- No destructive DB operation.
- User changes preserved.
- Baseline: 196 entries; final: 199 entries.
- Reports/appendices are documentation artifacts and should not be included in a source commit unless the user wants the audit report tracked.