# T1 — Tests

Files (created):
- `tests/unit/ui/test_compliance_workspace_helpers.py` — pure helper tests (no Streamlit):
  start/pause/resume/cancel/recover availability, current-stage-only begin/complete/skip/
  retry, J6/J8 never auto-complete, J9 skip-only, progress and stage rows.
- `tests/integration/ui/test_compliance_workspace.py` — Streamlit smoke test guarded by
  `pytest.importorskip("streamlit")` (skipped in this environment).

BEFORE: no tests for the Stepper.
AFTER: helper behaviour is covered by 7 passing tests; UI smoke is skipped when Streamlit
is unavailable (documented environment limitation).

Verification:
`PYTHONPATH=src python -m pytest tests/unit/ui tests/integration/ui -q` → 7 passed, 1 skipped.