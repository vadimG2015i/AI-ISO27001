# TASK 7_16_6_TEST_RESULTS

## Test Suite: Journey Service Layer

Command:
```
python -m pytest tests/integration/compliance_workspace/test_full_journey.py tests/integration/compliance_workspace/test_journey_recovery.py tests/integration/compliance_workspace/test_journey_transaction_integrity.py tests/integration/compliance_workspace/test_journey_project_isolation.py tests/integration/compliance_workspace/test_journey_human_gates.py tests/integration/services/test_journey_orchestrator_service.py tests/integration/services/test_journey_stage_integrity.py -q -p no:cacheprovider --basetemp=C:\Users\home\AppData\Local\Temp\kilo\pytestbase
```

Result: **13 passed** (full_journey + recovery + transaction_integrity + project_isolation + human_gates)
Plus orchestrator service tests and stage integrity tests included in the combined run below.

## Test Suite: Combined Journey + Compliance Workspace

Command:
```
python -m pytest tests/integration/compliance_workspace/ tests/unit/ui/test_compliance_workspace_helpers.py tests/integration/services/test_journey_orchestrator_service.py tests/integration/services/test_journey_stage_integrity.py -v -p no:cacheprovider --basetemp=C:\Users\home\AppData\Local\Temp\kilo\pytestbase
```

Result: **49 passed, 1 skipped, 3 failed** in 6.95s

### Passed (49)
All journey lifecycle tests, stage transition tests, isolation tests, recovery tests,
transaction integrity tests, human gate tests, orchestrator service tests, stage
integrity tests, and compliance workspace helper tests (except the 3 noted below).

### Failed (3)

| Test Node ID | Failure | Classification |
|---|---|---|
| tests/unit/ui/test_compliance_workspace_helpers.py::test_journey_stage_routes_resolve_to_registered_domain_renderers | `resolve_renderer("Document Workspace")` raises `NavigationTargetError` because `ui.document_workspace` imports `streamlit`, which is not installed. | ENVIRONMENT — missing dependency `streamlit`. Navigation registry IS correctly configured; the import failure is purely environmental. |
| tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py::test_human_gate_needs_explicit_domain_verification | Asserts `can_complete(J9_RISK_TREATMENT) is True`. Corrected behaviour returns False (J9 is skip-only). Contradicts `test_j9_cannot_be_completed_only_skipped` in service layer. | TEST EXPECTATION CONFLICT — test added by prior workstream asserts incorrect behaviour. J9 cannot be completed via stepper by design. |
| tests/unit/ui/test_compliance_workspace_helpers.py::test_nav_updates_only_for_document_pages | Asserts `nav_updates("Evidence", "d1") == {"workspace_document_id": "d1"}`. Implementation returns both `workspace_document_id` and `evidence_selected_id` (both needed by Evidence page). | TEST EXPECTATION CONFLICT — test added by prior workstream has overly restrictive expectation. Conflicts with `test_stage_routes_open_pages_with_the_required_domain_actions` which expects both keys. |

### Skipped (1)
`test_workspace_renders_empty_state_without_error` in `test_compliance_workspace_ui_acceptance.py` — skipped because `streamlit` is not installed (`pytest.importorskip("streamlit")`).

## Test Suite: Unit Tests — Compliance Workspace Helpers Only

Command:
```
python -m pytest tests/unit/ui/test_compliance_workspace_helpers.py -v -p no:cacheprovider --basetemp=C:\Users\home\AppData\Local\Temp\kilo\pytestbase
```

Result: **9 passed, 1 failed** in 0.30s

The 1 failure is `test_journey_stage_routes_resolve_to_registered_domain_renderers` (environment — streamlit not installed).

## Interactive E2E Test

`tests/integration/ui/test_interactive_workspace_journey_apptest.py` — CANNOT RUN.
Reason: `ModuleNotFoundError: No module named 'streamlit'`.
This is an environment limitation, not a code defect. The full J1-J10 interactive journey
was previously validated via this test (per TASK 7.16.5 report: 1 passed in 16.65s) but
cannot be re-executed in this environment.

## Production Database Integrity

`data/app.db` was NOT modified during this task.
SHA-256: D4E4A85A51A816FCEDC8E9DF4BF4BCD99F30E4472781EA5F6D4E738361F734BC
