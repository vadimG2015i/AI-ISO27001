# TASK 7.10.UI-02 Journey Traceability Matrix (J1–J10)

**Branch:** `feature/milestone-7-10`  
**HEAD:** `0e659b68980edd484f0e0b43512c629f10b9b0fb`  
**Authoritative sources:**
- `docs/architecture/WORKSPACE_JOURNEY_ARCHITECTURE.md` (§3 Stage → service mapping)
- `docs/architecture/WORKSPACE_JOURNEY_CONTRACTS.md` (§4 Permissions matrix, §5 Lifecycle)
- `src/iso_assistant/journey/contracts.py` (StageId enum, STAGE_ORDER)
- `tests/integration/compliance_workspace/test_full_journey.py` (J2→J10 reference test)
- `docs/PROJECT_CONTINUATION_BACKLOG.md` (UI-02 card, §87–116)

## Journey Definitions (Authoritative)

| ID | Stage | Service call (architecture §3) | Permission (§4) | Human gate | Defined in StageId enum? |
|----|-------|-------------------------------|-----------------|------------|--------------------------|
| J1 | Project Selection | `get_valid_selected_project` (existing) | VIEW_PROJECT | select | No — intentionally absent (app context) |
| J2 | Document Upload | `DocumentService.ingest_document` | UPLOAD_DOCUMENT | — | Yes |
| J3 | Document Intelligence | `AutomationService.execute_workflow(...)` or `DocumentIntelligenceService.process_document` | RUN_ANALYSIS | optional correction | Yes |
| J4 | Assessment Scope | `ComplianceAssessmentService.create_criterion_set` | RUN_ANALYSIS | confirm scope | Yes |
| J5 | Evidence Discovery | `PassageEvidenceService.suggest_for_control` / `create_from_passage` | RUN_ANALYSIS | — | Yes |
| J6 | Evidence Verification | `PassageEvidenceService.review_evidence` | REVIEW_GAP_ASSESSMENT | accept/reject | Yes |
| J7 | Compliance Assessment | `ComplianceAssessmentService.assess_control` | RUN_ANALYSIS | — (draft) | Yes |
| J8 | Human Review | `ComplianceAssessmentService.approve_snapshot` | REVIEW/APPROVE_GAP_ASSESSMENT | approve/reject | Yes |
| J9 | Risk & Treatment | `RiskAssessmentService.create_risk`/link; `RiskGovernanceService` | CREATE_RISK/UPDATE_RISK | accept (ACCEPT_RISK) | Yes |
| J10 | Assessment Report | `AssessmentReportService.generate_report` (+ export) | VIEW_PROJECT + RUN_ANALYSIS | final confirm (optional) | Yes |

Note: `StageId` enum in `contracts.py` explicitly states J1_PROJECT is "intentionally absent: project selection is application context, not a persisted executable stage". The executable order is J2→J10 per `STAGE_ORDER`.

## Traceability Table

| Journey | Definition source | UI entry point | Related tests | Expected outcome |
|---------|-------------------|----------------|---------------|------------------|
| J1 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Login → project selector (sidebar) | `test_project_switch_isolation_apptest.py`, `test_create_project_ui.py` | Project selected, journey context established |
| J2 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace start form → select document → "Start Journey" | `test_full_journey.py` (J2_UPLOAD) | Journey created, current_stage=J2_UPLOAD |
| J3 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace stepper → J3 → "Begin stage" → "Mark stage complete" | `test_full_journey.py` (J3_INTELLIGENCE), `test_journey_stage_integrity.py` | Stage completed, classification status terminal |
| J4 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace stepper → J4 → select verified criterion set → "Mark stage complete" | `test_full_journey.py` (J4_SCOPE, result_refs) | Stage completed with assessment_id in result_refs |
| J5 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace stepper → J5 → "Begin stage" → "Mark stage complete" | `test_full_journey.py` (J5_EVIDENCE_DISCOVERY) | Stage completed, candidate evidence exists |
| J6 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace stepper → J6 → Evidence page → accept/reject → "Verify decision and complete stage" | `test_full_journey.py` (J6_EVIDENCE_VERIFICATION), `test_journey_human_gates.py` | Stage WAITING_FOR_USER → COMPLETED after human decision |
| J7 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace stepper → J7 → "Begin stage" → "Mark stage complete" | `test_full_journey.py` (J7_ASSESSMENT) | Stage completed, draft snapshots created |
| J8 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace stepper → J8 → SoA/snapshot → approve → "Verify decision and complete stage" | `test_full_journey.py` (J8_HUMAN_REVIEW), `test_journey_human_gates.py` | Stage WAITING_FOR_USER → COMPLETED after approval |
| J9 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace stepper → J9 → Risk Register → skip with reason | `test_full_journey.py` (J9_RISK_TREATMENT), `test_journey_stage_integrity.py` | Stage SKIPPED with reason |
| J10 | `WORKSPACE_JOURNEY_ARCHITECTURE.md` §3 | Compliance Workspace stepper → J10 → select report → "Mark stage complete" | `test_full_journey.py` (J10_REPORT, result_refs) | Journey status=COMPLETED, all stages COMPLETED/SKIPPED |

## Cross-Cutting Flows Verified in Tests

| Flow | Test file | Coverage |
|------|-----------|----------|
| Pause/resume/cancel/recover | `test_journey_recovery.py`, `test_journey_transaction_integrity.py` | Journey lifecycle operations |
| RBAC human gates (J6, J8) | `test_journey_human_gates.py` | Permission enforcement on human-gated stages |
| Project isolation | `test_journey_project_isolation.py` | Cross-project access blocked |
| Transaction integrity (no commit in orchestrator) | `test_journey_transaction_integrity.py` | Orchestrator never calls commit |
| Stage integrity (future-stage, terminal mutation) | `test_journey_stage_integrity.py` | No future-stage acts, no terminal mutation |
| J9 skip-only | `test_journey_stage_integrity.py::test_j9_cannot_be_completed_only_skipped` | J9 cannot be auto-completed |
| UI acceptance (empty state, helpers) | `test_compliance_workspace_ui_acceptance.py`, `test_compliance_workspace_helpers.py` | Empty state, nav contract, renderer resolution |

## Known Defects Affecting J1–J10 (from DOC-01 / roadmap / backlog)

| ID | Location | Defect | Affected journey |
|----|----------|--------|------------------|
| D-01 | `journey_orchestrator_service.py:946` | `validate_stage_completion` checks `classification.status != "COMPLETED"`, but `DocumentIntelligenceService` writes `"CLASSIFIED"` | J3 |
| D-02 | `journey_orchestrator_service.py:1051` | `validate_stage_completion` checks `approval_status not in ("APPROVED","REJECTED")`, but service writes `"APPROVED_HUMAN"`/`"REJECTED_HUMAN"` | J8 |
| D-03 | `ui/compliance_workspace.py:301-302` | Nested button: `st.button("Start a new journey")` calls `_render_start_form()` inside button handler | J1 (restart after completion) |
| D-04 | `ui/compliance_workspace_helpers.py:36-38` | `STAGE_PAGE` maps J8–J10 to "Automation Center" instead of "Risk Register"/"Reports" | J8, J9, J10 |
| D-05 | `ui/compliance_workspace.py:204-206` (per DOC-01) | `complete_stage` called without `result_refs` (may be partially addressed in current code — verify in UI-02) | J4, J10 |

## Test Data Requirements (from test_full_journey.py)

| Entity | How seeded in UI flow |
|--------|----------------------|
| Document | Uploaded via Document Workspace, selected in Compliance Workspace start form |
| Classification | J3 intelligence processing result |
| Criterion set | Created via Document Workspace / Automation Center (verified) |
| Evidence | Created via PassageEvidenceService, reviewed via J6 |
| Snapshot | Created via ComplianceAssessmentService, approved via J8 |
| Risk | Created via RiskAssessmentService, skipped via J9 |
| Report | Generated via AssessmentReportService, selected via J10 |

## Execution Notes

- J1 is project selection (login + project selector), not a persisted journey stage.
- The reference test `test_full_journey.py` seeds test data directly via fixtures (`seed_classification`, `seed_criterion_set`, `seed_evidence`, `seed_snapshot`) and drives J2→J10 through `JourneyOrchestratorService` directly, NOT through the UI.
- UI-02 must execute the same J1→J10 sequence through the actual Streamlit UI, using real service calls, on an isolated temporary database.
- No real LLM/API calls; all verification is deterministic.
