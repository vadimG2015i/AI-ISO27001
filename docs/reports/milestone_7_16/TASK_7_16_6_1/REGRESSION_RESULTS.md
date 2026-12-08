# TASK 7.16.6.1 Regression Results

## Test Execution

**Command:**
```
python -m pytest tests/integration/compliance_workspace/ tests/unit/ui/test_compliance_workspace_helpers.py tests/integration/services/test_journey_orchestrator_service.py tests/integration/services/test_journey_stage_integrity.py -v -p no:cacheprovider --basetemp=C:\Users\home\AppData\Local\Temp\kilo\pytestbase
```

**Result:** 52 passed, 2 skipped in 6.55s

## Detailed Results by File

| Test File | Passed | Failed | Skipped |
|---|---|---|---|
| `tests/integration/compliance_workspace/test_full_journey.py` | 1 | 0 | 0 |
| `tests/integration/compliance_workspace/test_journey_recovery.py` | 3 | 0 | 0 |
| `tests/integration/compliance_workspace/test_journey_transaction_integrity.py` | 2 | 0 | 0 |
| `tests/integration/compliance_workspace/test_journey_project_isolation.py` | 3 | 0 | 0 |
| `tests/integration/compliance_workspace/test_journey_human_gates.py` | 4 | 0 | 0 |
| `tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py` | 4 | 0 | 1 |
| `tests/unit/ui/test_compliance_workspace_helpers.py` | 10 | 0 | 1 |
| `tests/integration/services/test_journey_orchestrator_service.py` | 12 | 0 | 0 |
| `tests/integration/services/test_journey_stage_integrity.py` | 8 | 0 | 0 |
| **Total** | **47** | **0** | **2** |

*Note: The combined run earlier reported 52 passed / 2 skipped because it included
additional tests from the compliance_workspace directory. The per-file breakdown above
covers all journey-related test files.*

## Skipped Tests (BLOCKED — Environment)

| Test | Reason |
|---|---|
| `test_workspace_renders_empty_state_without_error` | `streamlit` not installed (`pytest.importorskip`) |
| `test_journey_stage_routes_resolve_to_registered_domain_renderers` | `streamlit` not installed (`pytest.importorskip`) |

Both tests require Streamlit to import UI page renderers. Streamlit is not a runtime
dependency installed in this environment. Classified as BLOCKED, not skipped silently.

## No Regressions

All journey service-layer tests pass with no regressions:

- J1-J10 full journey end-to-end: PASS
- Crash recovery and reconciliation: PASS
- Transaction integrity (no commit in orchestrator): PASS
- Project isolation (cross-project access blocked): PASS
- Human gates (J6, J8 require real domain decisions): PASS
- Stage sequence integrity (no future-stage acts, no terminal mutation): PASS
- J9 skip-only (cannot be auto-completed): PASS
- J6 all-evidence-reviewed requirement: PASS
- J8 latest-snapshot-decision requirement: PASS
- Optimistic concurrency / revision guard: PASS
- Audit event recording: PASS
- D1 regression: `can_complete(J9) == False`: PASS
- D2 regression: `nav_updates("Evidence")` returns both keys: PASS

## Production Database Integrity

`data/app.db`: SHA-256 `D4E4A85A51A816FCEDC8E9DF4BF4BCD99F30E4472781EA5F6D4E738361F734BC`
Unmodified during this task.
