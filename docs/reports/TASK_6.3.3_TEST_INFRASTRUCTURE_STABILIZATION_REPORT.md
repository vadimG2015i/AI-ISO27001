# TASK 6.3.3 — Test Infrastructure Stabilization & Full Regression Gate

Date: 2026-11-26  
Repo: `C:\projects\backup\1511\AI-ISO27001`  
Baseline HEAD: `6616788 chore: exclude task reports from project checkpoint`

## 1. Scope and constraints

This task stabilized the existing test infrastructure and established a reproducible regression gate. No production code, public API, RBAC, data model, or business logic was changed. No dependencies were installed. No commits, pushes, resets, checkouts, cleans, stashes, or restores were performed.

All fixes are test-side and reversible:

- corrected test helpers that constructed untrusted `UserContext` objects;
- corrected fixtures that omitted required parent rows or identity tables;
- corrected invalid synthetic PDF fixtures;
- corrected workflow test input shape and analyzer registration;
- corrected one test expectation to match the production authentication exception contract.

## 2. Stage A — Testing baseline

### 2.1 Environment

- Python: `3.13.14`
- pytest: `9.2.0`
- SQLAlchemy: `2.1.8`
- pydantic: `2.14.3`
- streamlit: `1.67.0`
- reportlab: `5.1.0`
- python-docx: `1.2.0`
- openpyxl: `3.1.5`
- pypdf: `7.0.0`
- httpx: `0.28.1`
- coverage: `7.17.2`
- pytest-cov: `7.1.0`

Pytest configuration is in `pyproject.toml`:

- `testpaths = ["tests"]`
- `pythonpath = ["src"]`
- marker `llm_live` for opt-in real OpenAI tests.

### 2.2 Baseline commands

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pytest --version
.\.venv\Scripts\python.exe -m pip list
.\.venv\Scripts\python.exe -m pytest --collect-only -q
.\.venv\Scripts\python.exe -m pytest -q
```

Artifacts:

- `docs/reports/task_6_3_3/01_python_version.txt`
- `docs/reports/task_6_3_3/02_pytest_version.txt`
- `docs/reports/task_6_3_3/03_pip_list.txt`
- `docs/reports/task_6_3_3/04_collect_only.txt`
- `docs/reports/task_6_3_3/04_collect_exit.txt`
- `docs/reports/task_6_3_3/05_full_run.txt`
- `docs/reports/task_6_3_3/05_full_exit.txt`
- `docs/reports/task_6_3_3/06_failed_tests.txt`

### 2.3 Baseline result

- Collection: `1432 tests collected in 2.53s`, exit code `0`.
- Collection errors: none.
- Full run: `82 failed, 1343 passed, 7 skipped`, exit code `1`.
- Runtime: `115.24s`.

The 82 failures were not accepted as legacy by assumption. Each was reproduced on the current baseline and classified from its traceback.

## 3. Stage B — Test inventory and coverage map

Full collected counts per file are in `docs/reports/task_6_3_3/08_test_counts_by_file.txt`.

| Area | Representative tests | Levels present | Important gaps / external dependencies |
|---|---|---|---|
| Core / infrastructure | `test_db.py`, `test_migration_and_safety.py`, `test_task_05_5_db_integrity.py`, `test_identity_models.py`, `test_domain_config.py` | unit, file/temp DB, schema diagnostics | No migration downgrade test; no multi-connection contention test. |
| Security | `test_authentication.py`, `test_user_context_factory.py`, `test_security.py`, `test_security_regression.py`, `test_task_05_6b_e2e_34_session_revocation.py` | unit, service, trusted-context revalidation, project isolation, audit atomicity | No load/performance test; session revocation is covered but not under concurrent load. |
| Automation | `tests/unit/automation/**`, `tests/integration/automation/**`, `test_automation_service.py`, `test_automation_center_service.py`, `test_workflow_*` | unit, executor, observer, persistence, recovery, concurrency | No real process-crash recovery; no multi-worker race test. |
| Document processing | `test_document_pipeline.py`, `test_extractors.py`, `test_provenance_extraction.py`, `test_task_05_6b_e2e_08c2_valid_pdf.py`, `test_task_05_6b_evidence_ui.py` | unit, synthetic PDF/DOCX/XLSX, invalid-file validation, provenance | No real-world malformed corpus; no very large file test. |
| Semantic analysis | `tests/unit/analysis/**`, `tests/integration/analysis/**`, `tests/unit/llm/**`, `test_task_05_4_ai_integrity.py` | unit, fake/scripted LLM, adapter contracts, prompt-injection, provenance | Live OpenAI tests are opt-in and skipped; no real provider latency/failure test. |
| Human review | `test_findings_service.py`, `test_findings_persistence.py`, `test_findings_review_ui.py`, `test_source_locations.py` | unit, service, UI with fake Streamlit, history/audit | No concurrent approval test at DB level; no real browser UI test. |
| Reports & export | `tests/unit/reports/**`, `test_assessment_report_service.py`, `test_assessment_report_export_service.py`, `test_assessment_reports_ui.py` | unit, snapshot/fingerprint, PDF/DOCX/XLSX export, checksum, formula injection | No visual layout validation; no large-report performance test. |
| Risk engine | `tests/unit/risk/**`, `test_risk_service.py`, `test_risk_assessment_service.py`, `test_risk_monitoring_service.py`, `test_risk_register_ui.py` | unit, service, lifecycle, treatment, review, residual, notifications, escalation, RBAC, UI | No concurrent treatment-action update test; notification delivery is internal only. |
| UI | `test_automation_center_service.py`, `test_findings_review_ui.py`, `test_assessment_reports_ui.py`, `test_risk_register_ui.py`, `test_task_05_6a_streamlit_shell.py`, `test_task_05_6b_evidence_ui.py` | fake Streamlit AppTest, service integration, error handling | No Playwright/real browser; no visual regression. |
| E2E | `test_e2e_assessment_pipeline.py`, `test_task_05_6b_e2e_08c2_valid_pdf.py`, `test_e2e_harness_integrity.py`, `test_e2e08_*` | deterministic E2E, harness integrity, cleanup, runtime context | Live LLM smoke is opt-in and skipped; no full UI E2E. |

Coverage tooling was already installed (`pytest-cov`, `coverage`). It was used after the suite was green:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --cov=src/iso_assistant --cov-report=term-missing
```

Result: `TOTAL 9459 statements, 851 missed, 91%`, `1425 passed, 7 skipped`. Full output: `docs/reports/task_6_3_3/27_full_coverage.txt`.

## 4. Stage C — Failure classification

Exact per-test classification is in `docs/reports/task_6_3_3/28_failure_classification.csv`.

| Group | Count | Category | Root cause |
|---|---:|---|---|
| `test_security_regression.py` | 29 | TEST_DEFECT | `make_ctx` returned the raw token as `session_id` instead of the `AuthSession.id`; trusted revalidation rejected every context. |
| `test_document_pipeline.py` | 12 | TEST_DEFECT | `_analyst_context` referenced an undefined global `in_memory_db` and did not accept the test session. |
| `test_task_05_4_ai_integrity.py` | 11 | TEST_DEFECT | `_ctx` helper was undefined; calls did not pass the active session. |
| `test_gap_analysis_service.py` | 10 | TEST_DEFECT | Context fixtures built `UserContext` without an `AuthSession`/`session_id`. |
| `test_migration_and_safety.py` | 6 | TEST_DEFECT | `_analyst_context` was called without the required `db` argument. |
| `test_control_mapping.py` | 5 | TEST_DEFECT | `UserContext` objects were built without `AuthSession`/`session_id`. |
| `test_user_context_factory.py` | 3 | FIXTURE_DEFECT / TEST_DEFECT | Two fixtures pre-created memberships without parent `LocalUser` rows; one test expected `UnauthorizedActionError` where production raises `InvalidSessionError`. |
| `test_iso_workflow.py` | 2 | TEST_DEFECT | External input shape/key mismatch, unsupported `.txt` input, and no analyzer registered. |
| `test_task_05_5_db_integrity.py` | 1 | FIXTURE_DEFECT | Legacy audit-FK database lacked identity tables required by trusted-context revalidation. |
| `test_bootstrap.py` | 1 | FIXTURE_DEFECT | Hard-coded PDF bytes were not a parseable PDF. |
| `test_security.py` | 1 | TEST_DEFECT | `UserContext` built without `AuthSession`/`session_id`. |
| `test_task_05_6a_streamlit_shell.py` | 1 | TEST_DEFECT | `_ctx` helper was undefined. |

Totals: 78 `TEST_DEFECT`, 4 `FIXTURE_DEFECT`, 0 `PRODUCT_DEFECT`, 0 `ENVIRONMENT`, 0 `CONFIGURATION`, 0 `EXTERNAL_DEPENDENCY`, 0 `FLAKY`, 0 `LEGACY_KNOWN`, 0 `UNKNOWN`.

No production defect was found in the current baseline. Every failure was traced to test-side context construction, fixture setup, or invalid test data.

## 5. Stage D — Safe test-infrastructure fixes

Only the following test files were changed:

| File | Change |
|---|---|
| `tests/unit/test_security_regression.py` | Return `session_id=session_id` (the persisted `AuthSession.id`) instead of the raw token. |
| `tests/unit/test_control_mapping.py` | Build contexts through the existing `make_ctx` helper so each context has a real `AuthSession`. |
| `tests/unit/test_gap_analysis_service.py` | Build auditor/analyst contexts through `tests.conftest.make_user_context`. |
| `tests/unit/test_document_pipeline.py` | `_analyst_context(db, project_id)` now delegates to `make_user_context`; all call sites pass `in_memory_db`. |
| `tests/unit/test_migration_and_safety.py` | Pass `in_memory_db` into `_analyst_context`. |
| `tests/unit/test_task_05_4_ai_integrity.py` | Add a local `_ctx(db, project_id, ...)` wrapper over `make_ctx`; pass the active session. |
| `tests/unit/test_task_05_5_db_integrity.py` | Create identity tables in the legacy fixture and pass `db` into `_admin_ctx`. |
| `tests/unit/test_user_context_factory.py` | Pre-create parent `LocalUser` rows; use `MembershipStatus.SUSPENDED`; expect `InvalidSessionError`. |
| `tests/unit/test_security.py` | Use `make_user_context` for audit-history authorization. |
| `tests/integration/test_task_05_6a_streamlit_shell.py` | Replace undefined `_ctx` with `make_user_context(db, ...)`. |
| `tests/integration/automation/test_iso_workflow.py` | Use declared external keys with nested input payloads, generate a valid PDF, and register a no-op analyzer for the analysis node. |
| `tests/unit/automation/bootstrap/test_bootstrap.py` | Generate a valid PDF and use the declared nested external-input shape. |

No test was skipped, xfailed, deleted, moved, or weakened. No assertion was relaxed. No production file was modified.

## 6. Stage E — Isolation and determinism

Checks performed:

1. Forward order for security, recovery, findings, risk monitoring, reports, and E2E:
   - `100 passed, 1 skipped`, exit `0`.
2. Reverse order for the same group:
   - `100 passed, 1 skipped`, exit `0`.
3. Individual and repeated run of workflow concurrency, project isolation, and notification deduplication:
   - `3 passed` twice, exit `0`.
4. Full suite repeated with skip reasons:
   - `1425 passed, 7 skipped`, exit `0`.

Artifacts:

- `docs/reports/task_6_3_3/15_isolation_forward.txt`
- `docs/reports/task_6_3_3/16_isolation_reverse.txt`
- `docs/reports/task_6_3_3/17_isolation_individual.txt`
- `docs/reports/task_6_3_3/18_isolation_repeat.txt`
- `docs/reports/task_6_3_3/25_full_with_skip_reasons.txt`

Database isolation uses the existing function-scoped `in_memory_db` fixture or `tmp_path`-backed SQLite files. No test was changed to use a production database. The only untracked root-level `isolation_test.py` predates this task (timestamp 2026-11-25) and was not created or modified here.

The 7 skips are intentional and environment-gated:

- 4 live OpenAI tests require `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1`;
- 1 live LLM smoke test requires `RUN_LIVE_LLM=1` and a configured provider;
- 2 symlink tests require symlink privileges not available in this environment.

## 7. Stage F — Regression test gate

All commands use:

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m pytest ...
```

| Gate | Command | Result | Exit |
|---|---|---|---:|
| Gate 1 — Fast unit | `pytest tests/unit -q` | `1234 passed, 2 skipped` | 0 |
| Gate 2 — Service/integration | `pytest tests/integration/services -q` | `64 passed` | 0 |
| Gate 3 — Analysis/automation | `pytest tests/integration/analysis tests/integration/automation tests/unit/analysis tests/unit/automation -q` | `629 passed` | 0 |
| Gate 4 — Reports/risk | `pytest tests/unit/reports tests/unit/risk tests/integration/services/test_assessment_report_service.py tests/integration/services/test_assessment_report_export_service.py tests/integration/services/test_risk_assessment_service.py tests/integration/services/test_risk_monitoring_service.py tests/integration/test_assessment_reports_ui.py tests/integration/test_risk_register_ui.py -q` | `99 passed` | 0 |
| Gate 5 — Deterministic E2E | `pytest tests/integration/test_e2e_assessment_pipeline.py tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py tests/unit/test_e2e_harness_integrity.py tests/unit/test_e2e08_cleanup_helpers.py tests/unit/test_e2e08_runtime_context.py tests/unit/test_e2e08_smoke.py tests/unit/test_task_05_6b_e2e_34_session_revocation.py -q` | `63 passed, 1 skipped` | 0 |
| Gate 6 — Full regression | `pytest -q` | `1425 passed, 7 skipped` | 0 |

Gate artifacts:

- `20_gate1_unit.txt`
- `21_gate2_services.txt`
- `22_gate3_analysis_automation.txt`
- `23_gate4_reports_risk.txt`
- `24_gate5_e2e.txt`
- `14_full_after_fixes.txt` (Gate 6)
- `25_full_with_skip_reasons.txt` (Gate 6 with reasons)

Recommended ongoing gate order: Gate 1, Gate 2, Gate 3, Gate 4, Gate 5, Gate 6. Gate 6 is the release gate.

## 8. Remaining risks and explicitly not run

- Live OpenAI integration: not run; requires `ISO_ASSISTANT_RUN_LLM_INTEGRATION=1`.
- Live LLM E2E smoke: not run; requires `RUN_LIVE_LLM=1` and provider configuration.
- Real browser/Playwright UI verification: not performed; UI tests use Streamlit AppTest.
- Visual PDF/DOCX/XLSX layout review: not performed.
- Symlink-specific tests: skipped on this Windows environment without symlink privileges.
- Full `ruff` is not clean project-wide (pre-existing import-format findings); no new unused-import findings were introduced in the changed files.

## 9. Reproduction

From the repository root:

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests/unit -q
.\.venv\Scripts\python.exe -m pytest tests/integration/services -q
.\.venv\Scripts\python.exe -m pytest tests/integration/analysis tests/integration/automation tests/unit/analysis tests/unit/automation -q
.\.venv\Scripts\python.exe -m pytest tests/unit/reports tests/unit/risk tests/integration/services/test_assessment_report_service.py tests/integration/services/test_assessment_report_export_service.py tests/integration/services/test_risk_assessment_service.py tests/integration/services/test_risk_monitoring_service.py tests/integration/test_assessment_reports_ui.py tests/integration/test_risk_register_ui.py -q
.\.venv\Scripts\python.exe -m pytest tests/integration/test_e2e_assessment_pipeline.py tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py tests/unit/test_e2e_harness_integrity.py tests/unit/test_e2e08_cleanup_helpers.py tests/unit/test_e2e08_runtime_context.py tests/unit/test_e2e08_smoke.py tests/unit/test_task_05_6b_e2e_34_session_revocation.py -q
```

Expected final state: `1425 passed, 7 skipped`, exit code `0`.