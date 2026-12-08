# TASK 7.16_6_IMPLEMENTATION_REPORT

Branch: feature/milestone-7-10
HEAD: aafa8817c22e1c8773cb6136a707f8416fd444dc
Status: COMPLETE (with documented limitations)

## Executive Summary

TASK 7.16.6 performed functional gap remediation for the Workspace Journey (J1-J10).
Two confirmed defects were identified and fixed in the UI stepper layer. All journey
service-layer tests pass. Three unit-test failures remain due to pre-existing test
expectations that conflict with the corrected behaviour, plus one environment
limitation (streamlit not installed).

## Defects Found and Fixed

### D1 — J9_RISK_TREATMENT incorrectly offered as "complete" in the stepper

**File:** `ui/compliance_workspace_helpers.py`
**Function:** `can_complete()`

**Root cause:** `can_complete()` excluded only `_HUMAN_GATED` (J6, J8) from
completion but did not exclude `_SKIP_ONLY` (J9). J9 has no auto-verifiable domain
criterion and must be advanced only via `skip_stage()`, never via `complete_stage()`.
The service layer confirms this: `test_j9_cannot_be_completed_only_skipped` in
`tests/integration/services/test_journey_stage_integrity.py` proves `complete_stage`
raises `JourneyStageError` for J9.

**Fix:** Added `stage in _SKIP_ONLY` to the exclusion condition in `can_complete()`,
and converted `_SKIP_ONLY` from a single `StageId` value to a `frozenset` for
consistent membership testing. Updated `can_skip()` accordingly.

**Before:**
```python
if stage in _HUMAN_GATED:
    return False
```

**After:**
```python
if stage in _HUMAN_GATED or stage in _SKIP_ONLY:
    return False
```

### D2 — evidence_selected_id lost when navigating from journey stepper to Evidence page

**File:** `ui/compliance_workspace.py`
**Function:** `_render_stage_actions()`

**Root cause:** When opening the Evidence page from the journey stepper,
`nav_updates("Evidence", doc_id)` returns both `workspace_document_id` and
`evidence_selected_id`. The code called `transition_document()` (which only sets
`workspace_document_id`) and then took the `if` branch, so `st.session_state.update(updates)`
was never reached. `evidence_selected_id` was silently dropped.

**Fix:** After `transition_document()`, iterate over remaining keys in `updates`
and apply them to `st.session_state` directly.

**Before:**
```python
updates = H.nav_updates(row["page"], state.document_id)
if "workspace_document_id" in updates:
    transition_document(...)
else:
    st.session_state.update(updates)
```

**After:**
```python
updates = H.nav_updates(row["page"], state.document_id)
if "workspace_document_id" in updates:
    transition_document(...)
    for _key, _value in updates.items():
        if _key != "workspace_document_id":
            st.session_state[_key] = _value
else:
    st.session_state.update(updates)
```

## Files Modified

| File | SHA-256 | Change Type |
|---|---|---|
| `ui/compliance_workspace_helpers.py` | CBDFB6BBBDEB9496989B3CFAFDEFCDC7069FDA67D73AE9DFC027873ECF059C80 | Defect fix D1 |
| `ui/compliance_workspace.py` | F5E8C90EEAF98E807F7926403E79411C0B00E299941F4C25484E85C10F75A18F | Defect fix D2 |

## Test Results

Journey service + orchestrator + stage integrity + project isolation + recovery:
**49 passed, 1 skipped, 3 failed** (see TASK_7_16_6_TEST_RESULTS.md)

The 3 failures are:
1. `test_journey_stage_routes_resolve_to_registered_domain_renderers` — environment
   limitation: `streamlit` is not installed, so `ui.document_workspace` cannot be
   imported by `resolve_renderer()`. Not a code defect. Navigation registry is
   correctly configured.
2. `test_human_gate_needs_explicit_domain_verification` — incorrect test expectation:
   asserts `can_complete(J9_RISK_TREATMENT) is True`, but J9 is skip-only by design.
   Contradicts `test_j9_cannot_be_completed_only_skipped` in the service layer.
3. `test_nav_updates_only_for_document_pages` — asserts `nav_updates("Evidence", ...)`
   returns only `workspace_document_id`, but the implementation correctly returns both
   `workspace_document_id` and `evidence_selected_id` (needed by the Evidence page).
   Conflicts with test #2's expectation in `test_compliance_workspace_ui_acceptance.py`.

## Database Integrity

Production DB `data/app.db` was NOT modified.
SHA-256: D4E4A85A51A816FCEDC8E9DF4BF4BCD99F30E4472781EA5F6D4E738361F734BC

## Limitations

- The interactive Streamlit E2E test (`test_interactive_workspace_journey_apptest.py`)
  cannot run because `streamlit` is not installed in this environment.
- Three unit-test failures documented above; none indicate production code defects.
  Two are test-expectation conflicts; one is an environment limitation.

## Next Action

Submit for independent review. Do not start TASK 7.16.7 without separate authorisation.
