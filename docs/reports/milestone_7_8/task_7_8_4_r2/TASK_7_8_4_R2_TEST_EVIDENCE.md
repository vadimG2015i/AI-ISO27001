# TASK 7.8.4-R2 - Test Evidence

All commands were run from the repository root on Windows with Python 3.14.0 and
pytest 9.2.0. `PYTHONDONTWRITEBYTECODE` was not required; `-p no:cacheprovider`
was used where stated.

## T1. Targeted Verification Architecture tests

Command:

```powershell
python -m pytest tests/unit/verification -q --tb=short
```

Exit code: `0`

Result:

```text
117 passed, 1 skipped in 1.75s
```

The single skip is the symlink escape test, which is skipped when the platform
does not support symlink creation.

## T2. Full unit regression

Command:

```powershell
python -m pytest tests/unit -q --tb=short -p no:cacheprovider --continue-on-collection-errors
```

Exit code: `1`

Result:

```text
8 failed, 1701 passed, 12 skipped, 10 errors in 228.78s
```

Failures (all `ModuleNotFoundError: No module named 'httpx'`):

```text
FAILED tests/unit/runtime/test_default_analyzer.py::test_mock_provider_fails_closed
FAILED tests/unit/runtime/test_default_analyzer.py::test_unsupported_provider_fails_closed
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_provider_builds_analyzer
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_base_url
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_model
FAILED tests/unit/runtime/test_default_analyzer.py::test_invalid_provider_value_fails_closed
FAILED tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret
FAILED tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network
```

Representative traceback:

```text
tests\unit\runtime\test_default_analyzer.py:14: in test_mock_provider_fails_closed
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
```

Collection errors (10):

```text
ERROR tests/unit/llm/test_ollama_adapter.py            (httpx)
ERROR tests/unit/test_ai_provider_selection.py         (httpx)
ERROR tests/unit/test_config.py                        (httpx)
ERROR tests/unit/test_e2e08_cleanup_helpers.py         (missing docs.reports.evidence_05_6b_e2e_stabilization)
ERROR tests/unit/test_e2e08_runtime_context.py         (missing docs.reports.evidence_05_6b_e2e_stabilization)
ERROR tests/unit/test_e2e08_smoke.py                   (missing docs.reports.evidence_05_6b_e2e_stabilization)
ERROR tests/unit/test_e2e_harness_integrity.py         (missing sqlite_evidence)
ERROR tests/unit/test_ollama_provider.py               (httpx)
ERROR tests/unit/test_task_05_4_ai_integrity.py        (httpx)
ERROR tests/unit/test_workflow_correlation.py          (httpx)
```

## T3. Integration regression

Command:

```powershell
python -m pytest tests/integration -q --tb=short -p no:cacheprovider --continue-on-collection-errors
```

Exit code: `1`

Result:

```text
412 passed, 11 skipped, 1 warning, 17 errors in 345.75s
```

Collection errors (9): 8 modules import `streamlit`
(`test_assessment_reports_ui.py`, `test_backup_restore_ui.py`,
`test_data_integrity_ui.py`, `test_findings_review_ui.py`,
`test_risk_register_ui.py`, `test_task_05_6a_streamlit_shell.py`,
`test_task_05_6b_evidence_ui.py`, `test_ui_rbac.py`) and 1 missing repository
artifact (`test_task_05_6b_e2e_08c2_valid_pdf.py` ->
`docs/reports/evidence_05_6b_e2e_stabilization/harness.py`).

Setup errors (8): the browser journey fixtures start Streamlit and fail with
`RuntimeError: Streamlit exited early: ... No module named streamlit`.

Representative traceback:

```text
tests\integration\test_assessment_reports_ui.py:35: in <module>
    from ui import assessment_reports
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
```

## T4. Migration tests

Command:

```powershell
python -m pytest tests/unit/test_migrations.py -q --tb=short -p no:cacheprovider
```

Exit code: `0`

Result:

```text
10 passed in 0.21s
```

## T5. Concurrency and project integrity tests

Command:

```powershell
python -m pytest tests/integration/services/test_project_integrity.py -q --tb=short -p no:cacheprovider
```

Exit code: `0`

Result:

```text
7 passed in 12.94s
```

## T6. Full regression

Command:

```powershell
python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider
```

Exit code: `1`

Result:

```text
8 failed, 2113 passed, 23 skipped, 1 warning, 27 errors in 358.01s
```

The 8 failures and 27 errors are the union of T2 and T3 and have the same
environment causes. No Verification Architecture test failed.

## T7. Diff validation

Command:

```powershell
git diff --check
```

Exit code: `0`

Result: no whitespace errors. Git emitted only informational CRLF/LF warnings for
pre-existing tracked files.

## T8. Ruff

Command:

```powershell
python -m ruff check src/iso_assistant/verification tests/unit/verification
```

Exit code: `1`

Result:

```text
C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
```

Status: BLOCKED BY ENVIRONMENT. Ruff was not installed.

## T9. Security-focused tests

All of the following passed within T1:

- Secret redaction across `argv`, `workdir`, `explanation`, `evidence_refs`,
  `limitations` and capability detail:
  `test_result.py::test_secret_in_every_field_is_absent_from_whole_payload`.
- Workdir-only secret: `test_result.py::test_secret_only_in_workdir_is_redacted_in_command_and_workdir`.
- Path traversal: `test_capabilities.py::test_parent_traversal_outside_root_is_rejected`,
  `test_multi_level_parent_traversal_is_rejected`,
  `test_absolute_path_outside_root_is_rejected`.
- Symlink containment: `test_capabilities.py::test_symlink_escape_is_rejected_when_supported`
  (skipped where unsupported).
- Malformed capability declarations: `test_capabilities.py::test_declaration_file_missing_is_unknown`,
  `test_declaration_file_unreadable_is_unknown`.
- Invalid evaluator input: `test_evaluator.py::test_unknown_gate_id_rejected`,
  `test_duplicate_gate_id_rejected`.
- Contradictory regression records: `test_regression.py::test_unknown_category_is_reported_and_not_reclassified`,
  `test_two_distinct_records_with_same_node_id_are_duplicates`.

All secrets used in tests are synthetic markers.

## T10. Counter classification

| Counter | Unit | Integration | Full |
|---------|------|-------------|------|
| Passed | 1701 | 412 | 2113 |
| Failed | 8 | 0 | 8 |
| Skipped | 12 | 11 | 23 |
| Errors | 10 | 17 | 27 |
| Exit code | 1 | 1 | 1 |

Collection errors, setup errors, module-level skips and in-test skips are counted
separately and are not added to the collected-item totals.