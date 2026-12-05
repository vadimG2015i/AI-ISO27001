# TASK 7.7.4 — Test Results

Environment: Windows, Python 3.14, `PYTHONPATH=src` (via pyproject). `streamlit` and
`ruff` are NOT installed.

## Command 1 — remediation tests
```
python -m py_compile ui/navigation.py ui/auth.py src/iso_assistant/services/project_service.py tests/unit/ui/test_navigation_targets.py tests/unit/services/test_project_service.py
-> compile OK

python -m pytest tests/unit/ui/test_navigation_targets.py tests/unit/services/test_project_service.py tests/integration/compliance_workspace -q
-> 30 passed, 1 skipped in 4.43s
```
Skipped: `tests/integration/compliance_workspace/test_compliance_workspace_ui_acceptance.py::test_workspace_renders_empty_state_without_error`
(BLOCKED BY ENVIRONMENT — streamlit absent).

## Command 2 — RBAC/auth regression
```
python -m pytest tests/unit/test_security_regression.py tests/unit/test_authentication.py -q
-> 92 passed in 15.49s
```

## Coverage mapping
| Finding | Test |
|---|---|
| D1 safe resolver | `test_navigation_targets.py::test_resolve_renderer_unknown_label_raises`, `::test_resolve_renderer_missing_module_raises_nav_error` |
| D2 stale widget keys | `test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle` |
| D3 duplicate rows | `test_project_service.py::test_create_project_rejects_when_duplicates_already_exist` |
| D4 create toggle cleared | `test_navigation_targets.py::test_project_scoped_keys_include_record_widgets_and_create_toggle` |
| Part A regression | `test_project_service.py` (all), `test_navigation_targets.py` (mapping) |

## Not executed
- UI AppTests (`test_create_project_ui.py`, `test_navigation_ui.py`) — streamlit absent.
- `tests/integration/test_ui_rbac.py` — collection error (imports streamlit).
- Full repo regression — out of scope; only navigation/RBAC/creation subset run.

No skipped test is reported as passed.