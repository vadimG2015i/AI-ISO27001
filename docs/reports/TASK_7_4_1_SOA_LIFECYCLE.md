# TASK 7.4.1 — Statement of Applicability Lifecycle and Control Applicability Management

**Status:** PASS WITH LIMITATIONS  
**Branch:** `feature/document-ingestion`  
**Baseline HEAD:** `6616788`  
**Git status before:** 200 entries  
**Git status after:** 204 entries (no commit, no push, no destructive Git operation)

## 1. Summary

The existing SoA skeleton is now a working lifecycle service.

- SoA drafts are created from the existing ISO control catalog.
- Each control has applicability, justification, implementation status, owner role, target date and explicit risk/treatment/evidence links.
- Draft → Under Review → Approved workflow uses existing `SoAWorkflowStatus`.
- Approved versions are immutable history; changes create a new draft revision.
- Exclusions require a substantive justification and block approval when linked risks/treatments conflict.
- Assessment snapshots record the approved SoA version and fingerprint; SoA changes make assessments stale.
- `NOT_APPLICABLE` approval requires an approved SoA exclusion.
- Report snapshot v6 embeds SoA provenance; versions 1–5 remain readable.
- Migration 7 is additive.

## 2. Architecture review

### Existing assets reused

- `StatementOfApplicabilityItem` as the current projection.
- `SoAWorkflowStatus` for lifecycle states.
- `ISOControl` catalog.
- `Risk`, `RiskTreatment`, `PassageEvidence`, `AssessmentSnapshot`.
- `UserContext`, permissions `UPDATE_SOA` / `VERIFY_SOA` / `VIEW_PROJECT`.
- `AuditLogger` and existing audit actions `SOA_INITIALIZED`, `SOA_DECISION_UPDATED`, `SOA_VERIFIED`.

### Problems found

| Existing behavior | Risk | Fix | Files |
|---|---|---|---|
| SoA service was `NotImplementedError` | No lifecycle existed | Implemented service | `soa/service.py` |
| Only mutable current rows | No immutable approved history | Added `SoAVersion` / `SoAVersionItem` | `db/models.py`, `db/migrations.py` |
| No applicability workflow | No review/approval | Draft/review/approve/revision | `soa/service.py` |
| No explicit risk/treatment links | Name matching would be unsafe | Explicit JSON id links validated per project | `soa/service.py` |
| Exclusion only boolean | unjustified exclusion | Substantive justification + conflict checks | `soa/service.py` |
| Assessment did not depend on SoA | SoA changes did not invalidate decisions | SoA fingerprint in assessment | `compliance_assessment_service.py` |
| `NOT_APPLICABLE` used mutable current row | Unapproved SoA could be used | Approved SoA item required | `compliance_assessment_service.py` |
| Report had no SoA provenance | Reviewer could not audit SoA basis | Report v6 fields | `contracts.py`, `assessment_report_service.py` |

## 3. Lifecycle

1. `create_draft` builds one item per active catalog control.
2. `update_item` edits only drafts and validates project links.
3. `submit_for_review` validates justifications and conflicts.
4. `approve` requires `VERIFY_SOA`, validates completeness/conflicts, writes reviewer/time/rationale and synchronizes current rows.
5. `create_revision` copies the latest approved version into a new draft.
6. `list_versions`, `get_version`, `diff_versions` expose history.

## 4. Applicability and conflicts

- `is_applicable=False` requires at least 10 justification characters.
- Linked risk or treatment ids must belong to the project.
- An excluded control with linked risks/treatments is a conflict and cannot be submitted/approved.
- Missing links are shown as information gaps, not violations.
- Findings remain independent.

## 5. Assessment integration

- `AssessmentSnapshot` stores `soa_version_id`, `soa_fingerprint`, `soa_workflow_status`.
- The assessment fingerprint includes the approved SoA fingerprint.
- A new SoA approval changes the fingerprint and makes prior snapshots stale.
- `NOT_APPLICABLE` requires `get_effective_item` from the latest approved SoA version with `is_applicable=False` and substantive justification.
- Old snapshots are not rewritten.

## 6. RBAC and audit

- Create/edit/submit/revision: `UPDATE_SOA`.
- Approve: `VERIFY_SOA`.
- Read/history/diff: `VIEW_PROJECT`.
- Audit records actor, timestamp, rationale, version and fingerprint.

## 7. UI

The SoA page now provides:

- version selector and status/fingerprint;
- draft/revision creation;
- per-control editor with justification and explicit id links;
- conflict display;
- submit/approve actions;
- history and adjacent-version diff.

UI calls the service only; no direct DB access.

## 8. Testing

Commands used `$env:PYTHONPATH="src;."`.

### Targeted SoA and regression

`python -m pytest tests/unit/test_soa.py tests/unit/test_soa_lifecycle.py tests/unit/services/test_compliance_assessment_service.py tests/unit/services/test_criterion_provenance.py tests/integration/services/test_compliance_assessment_report_integration.py tests/integration/test_compliance_assessment_e2e.py tests/integration/test_criterion_provenance_e2e.py tests/integration/test_soa_assessment_integration.py tests/unit/reports tests/unit/test_migrations.py tests/unit/test_db.py -q`

Result: `68 passed in 7.49s`.

### Integration services

`python -m pytest tests/integration/services -q`

Result: `91 passed in 12.45s`.

### Unit suite (environment-blocked modules excluded)

Result: `1463 passed, 11 skipped, 8 failed in 149.11s`.

All 8 failures are missing-`httpx` environment failures in default-analyzer/config/diagnostics tests. No SoA or assessment test failed.

### Full integration suite

Not rerun. No full-suite PASS is claimed.

### Ruff

`ruff` is not installed. Ruff was not executed.

## 9. Limitations and residual risks

- Full suite and Ruff are not runnable in this environment.
- Browser/UI tests are not runnable because `streamlit` is absent.
- SoA completeness is reviewer-confirmed.
- Risk/treatment/evidence links are explicit and must be maintained.
- No automatic name-based linking.
- Legacy current SoA rows remain readable but are not used for new `NOT_APPLICABLE` approvals.

## 10. Git safety

- No commit, push, branch change, reset/checkout/clean/restore/stash.
- No dependency installation.
- No destructive database operation.
- User changes preserved.

## 11. Appendices

- `docs/reports/task_7_4_1/SOA_SERVICE_SOURCE.md`
- `docs/reports/task_7_4_1/DB_MODELS_SOURCE.md`
- `docs/reports/task_7_4_1/DB_MIGRATIONS_SOURCE.md`
- `docs/reports/task_7_4_1/COMPLIANCE_ASSESSMENT_SERVICE_SOURCE.md`
- `docs/reports/task_7_4_1/REPORT_CONTRACTS_SOURCE.md`
- `docs/reports/task_7_4_1/ASSESSMENT_REPORT_SERVICE_SOURCE.md`
- `docs/reports/task_7_4_1/UI_SOA_PAGE_SOURCE.md`
- `docs/reports/task_7_4_1/TEST_SOA_LIFECYCLE_UNIT.md`
- `docs/reports/task_7_4_1/TEST_SOA_ASSESSMENT_INTEGRATION.md`
- `docs/reports/task_7_4_1/TEST_COMPLIANCE_ASSESSMENT_UNIT.md`