# TASK 7.3.2 — Assessment Decision Logic and Criterion-Level Review

**Status:** PASS WITH LIMITATIONS  
**Branch:** `feature/document-ingestion`  
**Baseline HEAD:** `6616788`  
**Final Git status entries:** 199 (no commit, no push, no destructive Git operation)

## 1. Summary

Task 7.3.1 is corrected and extended without rewriting its evidence, snapshot, RBAC, audit or report architecture.

The previous engine inferred `NON_COMPLIANT` from accepted evidence plus an accepted finding and `PARTIALLY_COMPLIANT` from accepted evidence alone. That is not a defensible conformity decision. The corrected engine now:

- evaluates caller-supplied, versioned criteria against accepted current passage evidence;
- never invents official ISO normative criteria;
- requires a contradicted criterion for `NON_COMPLIANT`;
- requires every applicable criterion to be supported and normatively sourced for `COMPLIANT`;
- requires at least one supported criterion for `PARTIALLY_COMPLIANT`;
- returns `INSUFFICIENT_EVIDENCE` when evidence exists without criteria;
- returns `INFORMATION_ABSENT` when no evidence exists;
- persists criterion decisions and the pre-approval status;
- blocks approval when evidence or criteria changed after the preliminary snapshot;
- embeds criterion decisions and preliminary status in report snapshot v4 and renders them in PDF/DOCX/XLSX and the UI.

## 2. Mandatory architecture review

### Already present

- `ComplianceStatus` with all required values.
- `AssessmentSnapshot`, `PassageEvidence`, `PassageEvidenceControlLink`, `Finding`, `GapAssessment`, `StatementOfApplicabilityItem`.
- `ComplianceAssessmentService`, `PassageEvidenceService`, `GapAnalysisService`, `AssessmentReportService`.
- Immutable snapshot guards and version allocation.
- Report snapshot versioning and snapshot-only exports.
- RBAC through `UserContext` and `Permission`; audit through `AuditLogger`.

### Real problems found

- Accepted evidence plus an accepted finding automatically produced `NON_COMPLIANT`.
- Accepted evidence without a finding automatically produced `PARTIALLY_COMPLIANT`.
- No criterion-level decision existed.
- No preliminary/final status distinction existed.
- Approval did not detect changed criteria.
- Report snapshot v3 had no criterion decisions or preliminary status.

### Changes made

- Added `CriterionInput` and criterion evaluation to `ComplianceAssessmentService`.
- Added `preliminary_status` to `AssessmentSnapshot` and migration 5.
- Added criterion decisions to the deterministic evidence/criteria fingerprint.
- Added approval validation for criterion-backed decisions and stale fingerprints.
- Added report snapshot v4 fields and backward-compatible v1–v3 reading.
- Updated PDF/DOCX/XLSX and UI rendering.
- Added criterion-level unit, integration and E2E coverage.
- Updated Milestone 7 architecture documents.

## 3. Decision matrix

| Evidence | Criteria | Result |
|---|---|---|
| None | None | `INFORMATION_ABSENT` |
| Present but not accepted/current | None | `INSUFFICIENT_EVIDENCE` |
| Accepted current | None | `INSUFFICIENT_EVIDENCE` |
| Accepted current | No applicable criterion | `INSUFFICIENT_EVIDENCE` |
| Accepted current | At least one supported, none contradicted | `PARTIALLY_COMPLIANT` draft |
| Accepted current | Every applicable criterion supported and normative | `COMPLIANT` draft |
| Accepted current | At least one applicable criterion contradicted | `NON_COMPLIANT` draft |
| Any | Finding only | Finding is noted; it never determines conformity |

All conformity decisions remain `PENDING_HUMAN` until an authorized reviewer approves a new immutable snapshot.

## 4. Files changed or created

### Source

- `src/iso_assistant/services/compliance_assessment_service.py`
- `src/iso_assistant/db/models.py`
- `src/iso_assistant/db/migrations.py`
- `src/iso_assistant/reports/contracts.py`
- `src/iso_assistant/services/assessment_report_service.py`
- `src/iso_assistant/reports/export_renderers.py`
- `ui/document_workspace.py`
- `ui/assessment_reports.py`

### Tests

- `tests/unit/services/test_compliance_assessment_service.py`
- `tests/integration/services/test_compliance_assessment_report_integration.py`
- `tests/integration/test_compliance_assessment_e2e.py`

### Documentation

- `docs/architecture/MILESTONE_7_TARGET_ARCHITECTURE.md`
- `docs/architecture/MILESTONE_7_DATA_AND_TRACEABILITY_MODEL.md`
- `docs/reports/TASK_7_3_2_ASSESSMENT_DECISION_LOGIC.md`
- Appendices in `docs/reports/task_7_3_2/`

## 5. Model and migration

Migration 5 is additive and idempotent:

- adds nullable `assessment_snapshots.preliminary_status`;
- leaves existing rows readable;
- does not rewrite or delete assessment history.

`SCHEMA_VERSION` is now 5. Fresh databases create the column in migration 4's table definition and migration 5 verifies it before any `ALTER TABLE`.

## 6. Criterion and fingerprint semantics

`CriterionInput` is caller-supplied and closed:

- `criterion_id`
- `description`
- `source`
- `version`
- `normative`
- `applicable`
- `supporting_evidence_ids`
- `contradicting_evidence_ids`

A criterion is `CONTRADICTED` when accepted current evidence appears in its contradicting list, `SUPPORTED` when accepted current evidence appears in its supporting list, otherwise `NOT_SUPPORTED`.

The fingerprint includes evaluated criterion definitions and decisions. A changed criterion or changed evidence association makes an existing approval stale.

## 7. Approval safety

Approval now:

- requires `APPROVE_GAP_ASSESSMENT`;
- revalidates `NOT_APPLICABLE` against a verified SoA exclusion;
- recomputes the evidence/criteria fingerprint and rejects stale snapshots;
- validates the requested status against criterion decisions;
- inserts a new immutable snapshot with `preliminary_status` preserved;
- audits the human decision.

## 8. Report and UI

- Report snapshot version is `4.0.0`.
- Versions `1.0.0`, `2.0.0` and `3.0.0` remain readable.
- Embedded assessments include `preliminary_status` and `criteria`.
- PDF/DOCX include criterion summaries; XLSX includes a criteria column.
- Document workspace shows preliminary status and criterion decisions and accepts optional criterion JSON.
- Report detail shows preliminary status and criterion summaries.

## 9. Testing

Commands used `$env:PYTHONPATH="src;."`.

### Targeted tests

`python -m pytest tests/unit/services/test_compliance_assessment_service.py tests/integration/services/test_compliance_assessment_report_integration.py tests/integration/test_compliance_assessment_e2e.py tests/unit/test_migrations.py tests/unit/test_db.py tests/unit/reports -q`

Result: `45 passed in 4.78s`.

### Integration service suite

`python -m pytest tests/integration/services -q`

Result: `91 passed in 11.98s`.

### Unit suite (environment-blocked modules excluded)

Result: `1444 passed, 11 skipped, 8 failed in 88.73s`.

The 8 failures are all missing-`httpx` environment failures in default-analyzer/config/diagnostics tests. No assessment test failed.

### Full integration suite

The full integration suite was attempted with UI/browser/live-LLM modules excluded. It exceeded the 300-second command limit at 29%; no full-suite PASS is claimed.

### Ruff

`ruff` is not installed in this environment. Ruff could not be executed.

## 10. Known limitations

- Full suite and Ruff are not runnable in this environment.
- Browser/UI tests are not runnable because `streamlit` is absent.
- Criteria remain caller-supplied; no official ISO normative criteria set is bundled.
- Internal/non-normative criteria cannot produce an unqualified `COMPLIANT` result.
- No automatic event-driven reassessment; stale detection is at read/assessment/approval time.
- Legacy document links remain readable but are not promoted to passage evidence.

## 11. Git safety

- No `git commit`.
- No `git push`.
- No reset/checkout/clean/restore/stash.
- No branch change.
- No dependency installation.
- No destructive database operation.
- User changes were preserved.

## 12. Appendices

- `docs/reports/task_7_3_2/DECISION_MATRIX.md`
- `docs/reports/task_7_3_2/MIGRATION_5.md`
- `docs/reports/task_7_3_2/TEST_OUTPUT.md`