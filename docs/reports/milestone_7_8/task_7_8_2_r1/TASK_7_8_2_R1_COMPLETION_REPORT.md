# TASK 7.8.2-R1 — Completion Report

Task: 7.8.2-R1 Runtime Boundary & Context Isolation Remediation
Parent: TASK 7.8.2
Branch: `feature/document-ingestion`
Final status: **COMPLETE WITH LIMITATIONS**

Path note: the brief references `src/iso_assistant/ui/...`; the actual UI package
in this repository is top-level `ui/`. All findings were applied to the actual
files and this mapping is recorded here.

## 1. Executive summary

All six audit findings were remediated with focused changes and evidence:

- F-782-01 CLOSED — no-project and access-revoked paths now clear all
  project- and document-scoped state while preserving global/auth state.
- F-782-02 CLOSED — `SQLAlchemyError` is no longer converted to a logout; it is
  logged and re-raised to the CRITICAL boundary.
- F-782-03 CLOSED — a single `MAIN_PAGE_TARGETS` dispatch loop executes every
  main page through `execute_page`; no direct renderer branches remain.
- F-782-04 CLOSED — `widget_key` uses unambiguous length-prefixed encoding.
- F-782-05 CLOSED — full regression re-run; every failure/error classified with
  evidence (no `PRE_EXISTING_CONFIRMED` claims).
- F-782-06 CLOSED WITH LIMITATION — R1 delta is isolated and documented; pre-R1
  provenance is UNVERIFIED (no baseline commit).

Targeted: 55 passed. Full: 1985 passed, 21 skipped, 8 failed, 27 errors, exit 1
(all failures/errors are dependency/unknown, none TASK_REGRESSION).

## 2. Final status

COMPLETE WITH LIMITATIONS. Limitations: environment dependencies missing;
pre-R1 git provenance unverified; no browser/lint execution.

## 3. Original audit findings

F-782-01 project context not fully cleared; F-782-02 DB errors swallowed in
trusted session resolution; F-782-03 not all page renderers use `execute_page`;
F-782-04 `widget_key` not collision-resistant; F-782-05 regression failures
incorrectly classified; F-782-06 git preservation not proven.

## 4. Root causes

1. No-project branches cleared only document keys.
2. `resolve_trusted_session` included `SQLAlchemyError` in the invalid-session
   `except` tuple.
3. `run_app` used an `if/elif` chain; only the `NAV_PAGE_TARGETS` branch was
   wrapped.
4. `widget_key` joined parts with `|`, which is ambiguous.
5. Failure causes were asserted from names, not per-test exceptions.
6. No baseline snapshot existed; status counts alone cannot prove provenance.

## 5. Implemented remediation

| Finding | Change |
|---------|--------|
| F-782-01 | `get_valid_selected_project` and `render_project_selector` call `clear_project_context` when no projects are accessible; transitions use `transition_project`. |
| F-782-02 | `resolve_trusted_session` has a dedicated `except SQLAlchemyError: logger.exception(...); raise` before the invalid-session handler. |
| F-782-03 | Added `MAIN_PAGE_TARGETS` (superset of `NAV_PAGE_TARGETS`); `run_app` resolves and executes every page via `execute_page`. |
| F-782-04 | `widget_key` encodes each part as `<length>:<value>`. |
| F-782-05 | Re-ran full suite; classified each failure/error from actual exceptions. |
| F-782-06 | Captured baseline and final `status --short`, `diff --stat`, `diff --name-status`, untracked inventory. |

## 6. Files changed and reasons

| File | Reason |
|------|--------|
| `ui/context.py` | F-782-04 widget key encoding. |
| `ui/navigation.py` | F-782-03 `MAIN_PAGE_TARGETS`. |
| `ui/auth.py` | F-782-01/02/03. |
| `tests/unit/ui/test_context.py` | F-782-01/04 tests. |
| `tests/unit/ui/test_navigation_targets.py` | F-782-03 tests. |
| `tests/unit/ui/test_runtime.py` | F-782-02 tests. |

`ui/runtime.py` unchanged in R1 (already correct). No other files changed.

## 7. Tests added

- `test_no_accessible_projects_clears_project_and_document_state`
- `test_access_revoked_transition_clears_scoped_state`
- `test_first_login_without_project_preserves_global_state`
- `test_widget_key_is_unambiguous_with_delimiters`
- `test_widget_key_handles_unicode_and_empty_parts`
- `test_main_page_targets_cover_every_main_page`
- `test_nav_page_targets_are_a_subset_of_main_page_targets`
- `test_run_app_dispatches_every_page_through_execute_page`
- `test_database_infrastructure_errors_are_critical` (parametrized)
- `test_database_error_is_not_a_logout_message`

## 8. Targeted test results

```
python -m pytest tests/unit/ui/test_runtime.py tests/unit/ui/test_context.py \
  tests/unit/ui/test_navigation_targets.py \
  tests/unit/ui/test_compliance_workspace_helpers.py -q -p no:cacheprovider
55 passed in 0.27s
```

## 9. Full regression results

```
python -m pytest tests/unit tests/integration -q \
  --continue-on-collection-errors --tb=line -p no:cacheprovider
8 failed, 1985 passed, 21 skipped, 1 warning, 27 errors in 585.50s
exit=1
```

Collect-only: `2019 tests collected, 19 errors in 6.61s` (exit 1).

## 10. Classification of every failure/error

Failures (8) — all `DEPENDENCY_MISSING` (`httpx`), proven by
`ModuleNotFoundError: No module named 'httpx'`:

- `tests/unit/runtime/test_default_analyzer.py::test_mock_provider_fails_closed`
- `…::test_unsupported_provider_fails_closed`
- `…::test_ollama_provider_builds_analyzer`
- `…::test_ollama_requires_base_url`
- `…::test_ollama_requires_model`
- `…::test_invalid_provider_value_fails_closed`
- `tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret`
- `tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network`

Errors (27):

| Cause | Count | Classification | Evidence |
|-------|-------|----------------|----------|
| `httpx` missing | 6 | DEPENDENCY_MISSING | `ModuleNotFoundError` |
| `streamlit` missing (collection) | 8 | DEPENDENCY_MISSING | `ModuleNotFoundError` |
| `streamlit` missing (browser setup) | 8 | DEPENDENCY_MISSING | `RuntimeError: Streamlit exited early … No module named streamlit` |
| `docs.reports.evidence_05_6b_e2e_stabilization` missing | 3 | UNKNOWN_UNVERIFIED | `ModuleNotFoundError` (repo path absent) |
| `sqlite_evidence` missing | 1 | UNKNOWN_UNVERIFIED | `ModuleNotFoundError` |
| `harness.py` missing | 1 | UNKNOWN_UNVERIFIED | `FileNotFoundError` |

No failure/error is `TASK_REGRESSION`. No `PRE_EXISTING_CONFIRMED` claim is made.

## 11. Static analysis

- `python -m py_compile ui/runtime.py ui/context.py ui/auth.py ui/navigation.py` → exit 0.
- Ruff: BLOCKED BY ENVIRONMENT (not installed).
- Type checks: none configured/available.

## 12. Git baseline/final comparison

| Item | Before | After |
|------|--------|-------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c…` | `6616788c…` |
| `status --short` lines | 229 | 229 |
| Tracked modified | 31 | 31 |
| Untracked | 1200 | 1206 |
| Diffstat | 40 files, +7333/−3803 | 40 files, +7314/−3812 |

The +6 untracked are the R1 evidence artifacts. No commit, push, branch switch,
reset, clean, checkout or stash.

## 13. Known limitations

- `GIT PRESERVATION: UNVERIFIED — baseline evidence insufficient` for pre-R1
  provenance (no pre-change commit; 7.8.x files are untracked).
- No Streamlit/Playwright/ruff/httpx; UI runtime and lint not executed.
- Three `docs.reports…`/`sqlite_evidence`/`harness.py` errors remain
  UNKNOWN_UNVERIFIED.

## 14. SHA-256 manifest

See `TASK_7_8_2_R1_SHA256_MANIFEST.txt`.

## 15. Artifact inventory

- `TASK_7_8_2_R1_COMPLETION_REPORT.md`
- `TASK_7_8_2_R1_SOURCE_APPENDIX.md`
- `TASK_7_8_2_R1_TEST_APPENDIX.md`
- `TASK_7_8_2_R1_VERIFICATION_APPENDIX.md`
- `TASK_7_8_2_R1_GIT_PRESERVATION.md`
- `TASK_7_8_2_R1_SHA256_MANIFEST.txt`
- `TASK_7_8_2_R1_COMPLETE_AUDIT_BUNDLE.md`
- `appendices/A1…A7` (byte-identical source/test copies)
- `appendices/C1…C4` (raw outputs)
- `baseline_*` and `final_*` git evidence

## 16. Finding disposition

| Finding | Status |
|---------|--------|
| F-782-01 | CLOSED |
| F-782-02 | CLOSED |
| F-782-03 | CLOSED |
| F-782-04 | CLOSED |
| F-782-05 | CLOSED |
| F-782-06 | CLOSED WITH LIMITATION (pre-R1 provenance UNVERIFIED) |