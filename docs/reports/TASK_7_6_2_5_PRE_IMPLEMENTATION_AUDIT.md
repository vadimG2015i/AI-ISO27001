# TASK 7.6.2.5 — Pre-Implementation Audit

**Task:** End-to-End Compliance Workspace Acceptance (Critical)
**Status:** Complete
**Scope:** Prove the J2→J10 compliance journey works end-to-end through the real
domain services, including negative, isolation, human-gate, recovery and
transaction-integrity scenarios; add a UI acceptance check; produce a J2–J10
coverage table.

## 1. Existing assets reused (no new engine)

| Concern | Reused component |
|---|---|
| Journey state machine | `services/journey_orchestrator_service.py` (`JourneyOrchestratorService`) |
| Journey contracts | `journey/contracts.py` (`StageId`, `StageStatus`, `JourneyStatus`, `JourneyState`) |
| Document truth | `Document`, `DocumentClassification`, `DocumentIntelligenceService.get_classification` |
| Evidence truth | `PassageEvidence`, `DocumentPassage`, `PassageEvidenceService.list_for_document` / `review_evidence` |
| Assessment truth | `AssessmentCriterionSet`, `AssessmentSnapshot`, `ComplianceAssessmentService.get_criterion_set` / `get_latest` |
| Report truth | `AssessmentReportService.generate_report` / `get_report` |
| UI | `ui/compliance_workspace.py`, `ui/compliance_workspace_helpers.py` |
| Test harness | `tests/conftest.py` (`in_memory_db`, `sample_project`, `make_user_context`) |

No new production service, model, migration or dependency was introduced. The only
production change is a defect fix inside the orchestrator (see §3).

## 2. Verification-based completion contract

`complete_stage()` validates the authoritative domain state **before** claiming the
idempotency operation, then persists ids from `result_refs`. Stages J2–J10 map to:

| Stage | Authoritative read | Human gate |
|---|---|---|
| J2 Upload | document in project | no |
| J3 Intelligence | classification `COMPLETED` | no |
| J4 Scope | criterion set verified | no |
| J5 Evidence discovery | candidate evidence exists | no |
| J6 Evidence verification | every evidence ACCEPTED/REJECTED | **yes** |
| J7 Assessment | snapshot exists for control | no |
| J8 Human review | latest snapshot APPROVED/REJECTED | **yes** |
| J9 Risk treatment | not auto-completable | skippable only |
| J10 Report | report exists and readable | no |

## 3. Defect found during audit (fixed)

`validate_stage_completion()` read `job.assessment_id` / `job.report_id`, but those
identifiers are supplied by the caller via `result_refs` **at completion time** (the
criterion set is created during J4, the report during J10). Consequently J4 and J10
could never complete — a blocking integration defect.

**Fix:** `validate_stage_completion()` now accepts an optional `refs` argument and
prefers `refs["document_id"|"assessment_id"|"report_id"]` over the stored journey
fields; `complete_stage()` passes its `result_refs` through. Persistence already
copied `refs` onto the journey, so no other change was required. Covered by
`test_full_journey.py` (J4 and J10 now complete).

## 4. Test design

New package `tests/integration/compliance_workspace/`:

| File | Purpose |
|---|---|
| `_journey_fixtures.py` | ORM data seeding only (no behaviour) |
| `test_full_journey.py` | J2→J10 happy path through real services |
| `test_journey_project_isolation.py` | cross-project invisibility + foreign document refusal |
| `test_journey_human_gates.py` | J6/J8 block until human action; RBAC per stage |
| `test_journey_recovery.py` | clean recovery, blocked recovery, orphan-op reconciliation |
| `test_journey_transaction_integrity.py` | orchestrator never commits (behavioural + structural) |
| `test_compliance_workspace_ui_acceptance.py` | Streamlit render (skipped if absent) + pure helpers |

## 5. Environment limitations (pre-existing)

- `streamlit` not installed → UI render check skipped (environment-only).
- `ruff` unavailable → lint NOT VERIFIED.
- Legacy browser harness missing → full regression has env-only failures.

## 6. Exit criteria

- [x] Full J2→J10 E2E green through real services.
- [x] Negative isolation, human-gate, recovery and transaction-integrity scenarios green.
- [x] J4/J10 completion defect fixed and covered.
- [x] UI acceptance present (skips cleanly without Streamlit).
- [x] No commit/push, no dependency change.