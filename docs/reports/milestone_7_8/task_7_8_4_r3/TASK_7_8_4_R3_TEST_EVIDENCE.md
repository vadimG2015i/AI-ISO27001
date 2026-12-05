# TASK 7.8.4-R3 - Test Evidence

Working directory for every command: `C:\projects\backup\1511\AI-ISO27001`.
Python 3.14.0, pytest 9.2.0, Windows.

## T1. Targeted Verification tests

Command:

```powershell
python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider
```

Exit code: `0`

Result: `135 passed, 2 skipped in 0.45s`

The 2 skips are the two symlink-escape tests, which skip when the platform does not
support symlink creation.

Log: not saved separately (short run, full output captured in this report).

## T2. Unit regression

Command:

```powershell
python -m pytest tests/unit -q --tb=short -p no:cacheprovider
```

Exit code: `2`

Result: collection interrupted after 10 errors.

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

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T2_unit.log`

## T3. Integration regression

Command:

```powershell
python -m pytest tests/integration -q --tb=short -p no:cacheprovider
```

Exit code: `2`

Result: `4 skipped, 9 errors` (collection interrupted).

The 9 collection errors are 8 modules importing `streamlit` and 1 missing
repository artifact (`docs/reports/evidence_05_6b_e2e_stabilization/harness.py`).

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T3_integration.log`

## T4. Full available regression

Command:

```powershell
python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider
```

Exit code: `1`

Result: `8 failed, 2131 passed, 24 skipped, 1 warning, 27 errors in 559.18s`

Classification:

| Class | Count | Cause |
|-------|------:|-------|
| Assertion/execution failures | 8 | `ModuleNotFoundError: httpx` |
| Collection errors | 19 | `httpx` (17) and missing repository modules (2) |
| Setup errors | 8 | `streamlit` missing (browser fixtures) |
| Module-level skips | 4 | `pytest.importorskip("streamlit")` |
| In-test skips | 20 | environment-dependent tests |
| Deselected | 0 | none |

No Verification Architecture test failed. The 8 failures are the same
`tests/unit/runtime/test_default_analyzer.py` (6),
`tests/unit/test_config_safety.py` (1) and `tests/unit/test_diagnostics_service.py` (1)
failures caused by the missing `httpx` dependency.

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T4_full.log`

## T5. Whitespace check

Command:

```powershell
git diff --check
```

Exit code: `0`

Result: no whitespace errors; only informational CRLF/LF warnings for pre-existing
tracked files.

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T5_diffcheck.log`

## T6. Ruff

Command:

```powershell
python -m ruff check src/iso_assistant/verification tests/unit/verification
```

Exit code: `1`

Result:

```text
C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
```

Status: BLOCKED BY ENVIRONMENT. Ruff was not installed and was not installed by this task.

Log: `docs/reports/milestone_7_8/task_7_8_4_r3/T6_ruff.log`

## Counter summary

| Counter | T1 | T2 | T3 | T4 |
|---------|----|----|----|----|
| Passed | 135 | - | - | 2131 |
| Failed | 0 | - | - | 8 |
| Skipped | 2 | - | 4 | 24 |
| Errors | 0 | 10 | 9 | 27 |
| Exit code | 0 | 2 | 2 | 1 |

T2 and T3 were interrupted during collection, so no pass/fail totals are reported for them.