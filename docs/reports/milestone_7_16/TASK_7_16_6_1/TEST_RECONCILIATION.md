# TASK 7.16.6.1 Test Reconciliation

## Reconciled Failures

### Failure 1 — `test_human_gate_needs_explicit_domain_verification`

**File:** `tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py:135`

**Original assertion:** `H.can_complete(risk_state, StageId.J9_RISK_TREATMENT) is True`

**Problem:** J9_RISK_TREATMENT is skip-only by domain contract. `complete_stage(J9)` raises
`JourneyStageError` in the service layer (verified by `test_j9_cannot_be_completed_only_skipped`).
The test assertion contradicted the established domain rule.

**Resolution:** Changed assertion to `is False`. J9 cannot be completed via the stepper;
it can only be skipped via `skip_stage()` with a reason.

**Updated test line:**
```python
assert H.can_complete(risk_state, StageId.J9_RISK_TREATMENT) is False
```

**Status:** PASS after fix.

---

### Failure 2 — `test_nav_updates_only_for_document_pages`

**File:** `tests/unit/ui/test_compliance_workspace_helpers.py:109`

**Original assertion:** `H.nav_updates("Evidence", "d1") == {"workspace_document_id": "d1"}`

**Problem:** The implementation correctly returns both `workspace_document_id` and
`evidence_selected_id` for Evidence navigation. The test had an overly restrictive
expectation that dropped `evidence_selected_id`.

**Resolution:** Updated assertion to expect both keys. Added new regression test
`test_nav_updates_preserves_evidence_selected_id` verifying both keys are present
and non-document pages return empty dict.

**Updated test:**
```python
assert H.nav_updates("Evidence", "d1") == {
    "workspace_document_id": "d1",
    "evidence_selected_id": "d1",
}
```

**Status:** PASS after fix.

---

### Failure 3 — `test_journey_stage_routes_resolve_to_registered_domain_renderers`

**File:** `tests/unit/ui/test_compliance_workspace_helpers.py:114`

**Problem:** `resolve_renderer("Document Workspace")` imports `ui.document_workspace`,
which imports `streamlit`. Streamlit is not installed in this environment, causing
`ModuleNotFoundError`.

**Resolution:** Added `pytest.importorskip("streamlit", ...)` at the start of the test
so the skip is explicit with a clear reason. Classified as BLOCKED in the acceptance
matrix — the test cannot run without the Streamlit dependency.

**Status:** SKIPPED (BLOCKED — missing `streamlit` dependency).

---

## New Regression Tests Added

| Test | File | Purpose |
|---|---|---|
| `test_can_complete_excludes_human_gated_and_j9` | `tests/unit/ui/test_compliance_workspace_helpers.py:63` | D1 regression: J9 cannot be completed via stepper |
| `test_can_skip_only_j9_current` | `tests/unit/ui/test_compliance_workspace_helpers.py:79` | D1 regression: J9 can be skipped |
| `test_nav_updates_preserves_evidence_selected_id` | `tests/unit/ui/test_compliance_workspace_helpers.py:113` | D2 regression: Evidence nav preserves both keys |

## Verified Existing Tests (No Changes Needed)

| Test | File | Purpose |
|---|---|---|
| `test_j9_cannot_be_completed_only_skipped` | `tests/integration/services/test_journey_stage_integrity.py:187` | Service layer rejects complete_stage for J9 |
| `test_stage_routes_open_pages_with_the_required_domain_actions` | `tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py:61` | Integration: nav_updates returns both keys for Evidence |

## Summary

| Test | Before | After |
|---|---|---|
| `test_human_gate_needs_explicit_domain_verification` | FAILED (wrong expectation) | PASS |
| `test_nav_updates_only_for_document_pages` | FAILED (wrong expectation) | PASS |
| `test_journey_stage_routes_resolve_to_registered_domain_renderers` | FAILED (streamlit missing) | SKIPPED (BLOCKED) |
| `test_can_complete_excludes_human_gated_and_j9` | PASS | PASS |
| `test_can_skip_only_j9_current` | PASS | PASS |
| `test_nav_updates_preserves_evidence_selected_id` | N/A (new) | PASS |
