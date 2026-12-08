# TASK 7_16_6_GAP_REMEDIATION_MATRIX

| Gap ID | Journey Stage | File | Function | Defect | Fix Applied | Verified By |
|---|---|---|---|---|---|---|
| D1 | J9_RISK_TREATMENT | ui/compliance_workspace_helpers.py | can_complete() | J9 offered as "complete" in stepper but is skip-only by design. Service layer rejects complete_stage for J9 (JourneyStageError). | Added `stage in _SKIP_ONLY` to exclusion; `_SKIP_ONLY` converted to frozenset; `can_skip()` updated for membership test. | test_can_complete_excludes_human_gated_and_j9 (unit), test_j9_cannot_be_completed_only_skipped (integration) |
| D2 | J2_UPLOAD (Evidence page nav) | ui/compliance_workspace.py | _render_stage_actions() | evidence_selected_id dropped when navigating from stepper to Evidence page; transition_document() only sets workspace_document_id. | After transition_document(), apply remaining updates keys (evidence_selected_id) to st.session_state directly. | Manual code review; nav_updates returns both keys; compliance_workspace.py applies both |

## GAPs from TASK 7.16.5

TASK 7.16.5 produced only stub reports (3 lines each, "PASS WITH LIMITATIONS") with no detailed gap register, no defect IDs, no reproduction steps. The six files (ARCHITECTURE_REVIEW, COMPLETION_REPORT, EVIDENCE_INDEX, GAP_REGISTER, SHA256SUMS, TEST_RESULTS, WORKFLOW_MATRIX) contain no actionable gap data. TASK 7.16.6 performed independent inspection of the journey source code and tests to identify real defects.

## Workflow Lifecycle Verification

- Stage transitions enforced via JOURNEY_TRANSITIONS and STAGE_TRANSITIONS tables in `src/iso_assistant/journey/contracts.py`.
- `_assert_stage_mutable()` in `JourneyOrchestratorService` blocks acting on non-current stages, future stages, and terminal journeys.
- J9_RISK_TREATMENT is skip-only (cannot be completed via stepper or service layer without related risks).
- J6_EVIDENCE_VERIFICATION and J8_HUMAN_REVIEW are human-gated (cannot be auto-completed).
- Idempotent completion: re-completing a completed stage is a no-op and reconciles orphan operation rows.

## Persistence and Recovery Verification

- Orchestrator never calls `db.commit()`; only `db.flush()` within caller's transaction (verified by test_orchestrator_never_calls_commit and source scan).
- Optimistic revision guard via `_guarded_update()` with conditional UPDATE on `revision`.
- `recover_journey()` moves RECOVERY_REQUIRED → RUNNING when no in-flight operation exists.
- `JourneyRecoveryRequiredError` raised when an in-flight operation blocks recovery.
- Audit events recorded for all lifecycle mutations (JOURNEY_CREATED, STAGE_STARTED, STAGE_COMPLETED, etc.).

## Idempotency Verification

- `start_journey()` is idempotent (returns existing active journey for same project/document).
- `complete_stage()` is idempotent (returns existing state if already COMPLETED; reconciles orphan ops).
- `_claim_operation()` uses durable `AssessmentJobOperation` rows with unique operation keys to prevent duplicate execution.

## Domain Integrity Verification

- All stage verification reads authoritative domain services (document_intelligence, passage_evidence, compliance_assessment, assessment_report).
- Orchestrator performs no domain mutation.
- Project isolation: `_load()` filters by `project_id`; cross-project access raises `JourneyNotFoundError` (no existence leak).
- Human gates (J6, J8) require real domain decisions before stage completion.

## Error Handling Verification

- `compliance_workspace.py:_run()` catches JourneyConflictError, JourneyNotFoundError, UnauthorizedActionError, JourneyTransitionError, JourneyStageError, JourneyRecoveryRequiredError, and generic Exception separately with appropriate UI messages.
- No stack traces or internals leaked to UI (GENERIC_SAVE_ERROR for unexpected errors).
- Journey errors are typed (JourneyError hierarchy) for distinguishable handling.
