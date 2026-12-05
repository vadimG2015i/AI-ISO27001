# TASK 7.3.3 — Criterion Provenance, Coverage Completeness and Conflict Resolution

**Status:** PASS WITH LIMITATIONS  
**Branch:** `feature/document-ingestion`  
**Baseline HEAD:** `6616788`  
**Git status before:** 199 entries  
**Git status after:** 200 entries (no commit, no push, no destructive Git operation)

## 1. Summary

Task 7.3.2 is extended so that criteria, source authority, completeness and evidence associations are explicitly governed and reviewable.

Key outcomes:

- Caller-supplied `normative=True` and free-text `source` are treated as claims, not proof.
- Criterion sets carry source document/version/location, set version, criteria fingerprint, completeness status, source verification status, normative basis, reviewer and review time.
- Evidence-to-criterion associations are proposals until an authorized reviewer accepts them.
- `COMPLIANT` requires a verified complete criterion set from a verified normative source, with every applicable criterion supported by accepted current evidence.
- Unresolved support/contradiction conflicts produce `INSUFFICIENT_EVIDENCE`.
- `OUT_OF_SCOPE` is represented explicitly.
- Snapshot and report v5 persist criterion-set provenance, completeness, source verification and conflicts.
- Migration 6 is additive; report versions 1–4 remain readable.

## 2. Initial state and architecture review

### Existing behavior

- `CriterionInput` accepted caller-defined criteria, `source`, `normative`, and evidence id lists.
- `AssessmentSnapshot` stored criteria and preliminary status.
- Evidence acceptance required accepted/current passage evidence and an accepted control link.
- Approval required `APPROVE_GAP_ASSESSMENT` and a matching fingerprint.
- Report snapshot v4 embedded criteria and preliminary status.

### Risks found

| Existing behavior | Risk | Fix | Files |
|---|---|---|---|
| Caller `normative=True` was effective | Unverified source could claim normative authority | Criterion set source verification required | `compliance_assessment_service.py`, `models.py`, `migrations.py` |
| Free-text `source` was trusted | Arbitrary text could appear authoritative | Source type/document/version/location and verification status stored | same |
| Caller evidence id lists were used directly | Evidence could support/contradict without review | Reviewed `AssessmentCriterionEvidenceLink` required | same |
| No completeness state | Incomplete set could support COMPLIANT | Completeness status and reviewer verification required | same |
| No conflict state | Contradictory evidence could produce a false conclusion | `CONFLICTED` criteria force `INSUFFICIENT_EVIDENCE` | same |
| No scope state | Out-of-scope control could be assessed | `in_scope` / `OUT_OF_SCOPE` | same |
| Report v4 lacked provenance | Reviewer could not audit source/completeness | Report v5 fields | `contracts.py`, `assessment_report_service.py`, `export_renderers.py` |

## 3. Models and migration

Migration 6 adds:

- `assessment_criterion_sets`
- `assessment_criterion_evidence_links`
- snapshot columns: `criterion_set_id`, `criterion_set_version`, `criterion_set_fingerprint`, `completeness_status`, `source_verification_status`, `conflicts_json`

`SCHEMA_VERSION` is now 6. Migration 6 is additive and idempotent. Existing assessment/report history is not rewritten.

## 4. Source trust rules

A criterion is normatively effective only when:

- its criterion set has `source_verification_status = VERIFIED`;
- the set has a non-empty `normative_basis`;
- the criterion itself has `normative=True` and a `normative_basis`;
- the set completeness is `VERIFIED_COMPLETE` for COMPLIANT/PARTIALLY_COMPLIANT.

`SOURCE_NON_NORMATIVE` is explicitly non-normative and cannot support COMPLIANT.

## 5. Evidence and conflict rules

Evidence associations are created as `PROPOSED`. Acceptance requires `REVIEW_GAP_ASSESSMENT` and accepted/current passage evidence linked to the control.

At assessment:

- only accepted links to accepted current evidence count;
- support + contradiction on the same criterion is `CONFLICTED`;
- any unresolved conflict forces `INSUFFICIENT_EVIDENCE`;
- stale/unaccepted evidence does not support or contradict;
- cross-project evidence cannot be proposed into a project criterion set.

## 6. Decision matrix

| Situation | Preliminary result |
|---|---|
| No evidence and no criteria | `INFORMATION_ABSENT` |
| Criteria exist, evidence absent | `INSUFFICIENT_EVIDENCE` |
| Evidence exists, criteria absent | `INSUFFICIENT_EVIDENCE` |
| Evidence unaccepted/stale | `INSUFFICIENT_EVIDENCE` |
| Source unverified | `INSUFFICIENT_EVIDENCE` |
| Completeness not verified | `INSUFFICIENT_EVIDENCE` |
| Unresolved conflict | `INSUFFICIENT_EVIDENCE` |
| Verified source + contradicted applicable criterion | `NON_COMPLIANT` draft |
| Verified complete set + partial support, no conflict | `PARTIALLY_COMPLIANT` draft |
| Verified complete normative set + all applicable supported | `COMPLIANT` draft |
| Verified SoA exclusion | `NOT_APPLICABLE` via approval flow |
| Control outside scope | `OUT_OF_SCOPE` |

Findings remain independent and never determine conformity alone.

## 7. RBAC and audit

- Criterion-set creation: `RUN_ANALYSIS`.
- Criterion-set verification: `APPROVE_GAP_ASSESSMENT`.
- Evidence-link review: `REVIEW_GAP_ASSESSMENT`.
- Assessment approval: `APPROVE_GAP_ASSESSMENT`.
- Audit records reviewer, timestamp, rationale, completeness/source status and fingerprint changes.
- Assessment snapshots remain immutable; approval/rejection create new versions.

## 8. UI and reports

Document Workspace now shows and manages:

- criterion-set source/version/location;
- completeness and source verification;
- proposed evidence links and accept/reject actions;
- snapshot completeness/source/conflicts;
- criterion decisions.

Report Detail and PDF/DOCX/XLSX show completeness, source verification and conflict count from the stored snapshot. Export does not recompute assessment.

## 9. Testing

Commands used `$env:PYTHONPATH="src;."`.

### Targeted 7.3.3 and regression

`python -m pytest tests/unit/services/test_compliance_assessment_service.py tests/unit/services/test_criterion_provenance.py tests/integration/services/test_compliance_assessment_report_integration.py tests/integration/test_compliance_assessment_e2e.py tests/integration/test_criterion_provenance_e2e.py tests/unit/reports tests/unit/test_migrations.py tests/unit/test_db.py -q`

Result: `59 passed in 7.43s`.

### Integration services

`python -m pytest tests/integration/services -q`

Result: `91 passed in 12.74s`.

### Unit suite (environment-blocked modules excluded)

Result: `1457 passed, 11 skipped, 8 failed in 145.83s`.

All 8 failures are missing-`httpx` environment failures in default-analyzer/config/diagnostics tests. No assessment test failed.

### Full integration suite

Not rerun in this task. The prior full integration attempt exceeded the command limit; no full-suite PASS is claimed.

### Ruff

`ruff` is not installed. Ruff was not executed.

## 10. Limitations and residual risks

- Full suite and Ruff are not runnable in this environment.
- Browser/UI tests are not runnable because `streamlit` is absent.
- No official ISO normative criteria set is bundled; source verification is a reviewer assertion backed by provenance.
- Criterion-set completeness is reviewer-confirmed, not automatically inferred.
- Legacy document links remain non-passage evidence.
- No automatic event-driven reassessment; stale detection is at read/assessment/approval time.

## 11. Git safety

- No `git commit`.
- No `git push`.
- No branch change.
- No reset/checkout/clean/restore/stash.
- No dependency installation.
- No destructive database operation.
- User changes preserved.

## 12. Appendices

Full source and test contents:

- `docs/reports/task_7_3_3/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md`
- `docs/reports/task_7_3_3/DB_MODELS_SOURCE.md`
- `docs/reports/task_7_3_3/DB_MIGRATIONS_SOURCE.md`
- `docs/reports/task_7_3_3/REPORT_CONTRACTS_SOURCE.md`
- `docs/reports/task_7_3_3/ASSESSMENT_REPORT_SERVICE_SOURCE.md`
- `docs/reports/task_7_3_3/EXPORT_RENDERERS_SOURCE.md`
- `docs/reports/task_7_3_3/UI_DOCUMENT_WORKSPACE_SOURCE.md`
- `docs/reports/task_7_3_3/UI_ASSESSMENT_REPORTS_SOURCE.md`
- `docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_UNIT.md`
- `docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_UNIT.md`
- `docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_REPORT_INTEGRATION.md`
- `docs/reports/task_7_3_3/TEST_COMPLIANCE_ASSESSMENT_E2E.md`
- `docs/reports/task_7_3_3/TEST_CRITERION_PROVENANCE_E2E.md`