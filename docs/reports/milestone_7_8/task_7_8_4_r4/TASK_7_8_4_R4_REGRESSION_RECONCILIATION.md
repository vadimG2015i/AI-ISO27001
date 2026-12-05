# TASK 7.8.4-R4 - Regression Evidence Reconciliation

All values were recomputed from the R4 logs in this directory. Original logs were not modified.

## 1. Baseline table (verified)

| Evidence | Collection errors | Setup errors | Test failures | Passed | Skipped | Exit code |
|----------|------:|------:|------:|------:|------:|------:|
| T2 unit collection (`F2_unit.log`) | 10 | 0 | 0 | - | - | 2 |
| T3 integration collection (`F2_integration.log`) | 9 | 0 | 0 | - | 4 | 2 |
| T4 full regression (`F2_full.log`) | 19 | 8 | 8 | 2145 | 24 | 1 |

T4 summary line: `8 failed, 2145 passed, 24 skipped, 1 warning, 27 errors in 586.55s`.

## 2. T2 - Unit collection error breakdown

| Cause | Count | Affected modules |
|-------|------:|------------------|
| Missing `httpx` | 6 | `tests/unit/llm/test_ollama_adapter.py`; `tests/unit/test_ai_provider_selection.py`; `tests/unit/test_config.py`; `tests/unit/test_ollama_provider.py`; `tests/unit/test_task_05_4_ai_integrity.py`; `tests/unit/test_workflow_correlation.py` |
| Missing evidence package | 3 | `tests/unit/test_e2e08_cleanup_helpers.py`; `tests/unit/test_e2e08_runtime_context.py`; `tests/unit/test_e2e08_smoke.py` |
| Missing `sqlite_evidence` | 1 | `tests/unit/test_e2e_harness_integrity.py` |
| **Total** | **10** | |

## 3. T3 - Integration collection error breakdown

| Cause | Count | Affected modules (exact log paths) |
|-------|------:|------------------------------------|
| Missing `streamlit` | 8 | `tests/integration/test_assessment_reports_ui.py`; `test_backup_restore_ui.py`; `test_data_integrity_ui.py`; `test_findings_review_ui.py`; `test_risk_register_ui.py`; `test_task_05_6a_streamlit_shell.py`; `test_task_05_6b_evidence_ui.py`; `test_ui_rbac.py` |
| Missing `harness.py` / evidence package | 1 | `tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py` |
| **Total** | **9** | |

T3 was interrupted during collection, so the 4 skips are module-level skips counted before interruption; no setup errors occurred.

## 4. T4 - Full regression breakdown

| Category | Count | Classification |
|----------|------:|----------------|
| Collection errors | 19 | 6 `httpx`, 3 missing evidence package, 1 `sqlite_evidence`, 8 `streamlit`, 1 missing `harness.py` |
| Browser/fixture setup errors | 8 | Missing `streamlit` |
| Execution failures | 8 | `ModuleNotFoundError: httpx` |
| Passed | 2145 | Passed |
| Skipped | 24 | 4 module-level + 20 in-test |
| Warnings | 1 | Pydantic V2 `.copy()` deprecation |
| **Total errors** | **27** | 19 collection + 8 setup |
| **Exit code** | **1** | Did not pass |

### 4.1 The eight execution failures

| # | Exact test identifier | Error class | Message | Missing dependency | Kind | Log |
|---|------------------------|-------------|---------|--------------------|------|-----|
| 1 | `tests/unit/runtime/test_default_analyzer.py::test_mock_provider_fails_closed` | `ModuleNotFoundError` | `No module named 'httpx'` | `httpx` | execution | `F2_full.log` |
| 2 | `tests/unit/runtime/test_default_analyzer.py::test_unsupported_provider_fails_closed` | `ModuleNotFoundError` | `No module named 'httpx'` | `httpx` | execution | `F2_full.log` |
| 3 | `tests/unit/runtime/test_default_analyzer.py::test_ollama_provider_builds_analyzer` | `ModuleNotFoundError` | `No module named 'httpx'` | `httpx` | execution | `F2_full.log` |
| 4 | `tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_base_url` | `ModuleNotFoundError` | `No module named 'httpx'` | `httpx` | execution | `F2_full.log` |
| 5 | `tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_model` | `ModuleNotFoundError` | `No module named 'httpx'` | `httpx` | execution | `F2_full.log` |
| 6 | `tests/unit/runtime/test_default_analyzer.py::test_invalid_provider_value_fails_closed` | `ModuleNotFoundError` | `No module named 'httpx'` | `httpx` | execution | `F2_full.log` |
| 7 | `tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret` | `ModuleNotFoundError` | `No module named 'httpx'` | `httpx` | execution | `F2_full.log` |
| 8 | `tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network` | `ImportError` | `import error in iso_assistant.llm.ollama_adapter: No module named 'httpx'` | `httpx` | execution | `F2_full.log` |

### 4.2 The eight setup errors

All are browser fixtures that start Streamlit and fail with
`RuntimeError: Streamlit exited early: ... No module named streamlit`:

1. `tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey`
2. `tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls`
3. `tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules`
4. `tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey`
5. `tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey`
6. `tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey`
7. `tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario`
8. `tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios`

Kind: fixture/setup. Missing dependency: `streamlit`. Log: `F2_full.log`.

## 5. Count arithmetic

- T2: 6 + 3 + 1 = 10 collection errors.
- T3: 8 + 1 = 9 collection errors.
- T2 + T3: 10 + 9 = 19 collection errors.
- T4: 19 collection + 8 setup = 27 errors.
- T4: 8 failed, 2145 passed, 24 skipped.
- T4 skips: 4 module-level + 20 in-test = 24.

All identities hold against the R4 logs.

## 6. Terminology

- **Collection error**: a test module could not be imported; no test item from that module exists.
- **Execution failure**: a collected test ran and failed.
- **Fixture/setup error**: a fixture required by collected tests could not start.
- **Module-level skip**: an entire module was skipped via `pytest.importorskip`; contributes one skipped outcome.
- **In-test skip**: an individual test item was skipped.
- Collection errors are not added to collected outcomes and are not ordinary failures.

## 7. Pre-existing status

The immediate cause (missing dependency/artifact) is VERIFIED from the tracebacks.
Pre-existing status is NOT VERIFIED: no baseline comparison is available, so the 8
failures and 27 errors are not proven to predate TASK 7.8.4. The full regression gate
is not passed.