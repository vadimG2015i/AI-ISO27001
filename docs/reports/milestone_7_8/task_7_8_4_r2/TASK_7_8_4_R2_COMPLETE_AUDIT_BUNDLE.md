# TASK 7.8.4-R2 - Complete Audit Bundle

- Generated (UTC): 2026-12-01T19:57:32.628646+00:00
- Repository HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Branch: `feature/document-ingestion`
- Contents: completion report, findings register, test evidence, Git state, source inventory, architecture delta, source appendix, test appendix, manifest.

## Included artifacts

- `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_COMPLETION_REPORT.md`
- `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_FINDINGS_REGISTER.md`
- `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_TEST_EVIDENCE.md`
- `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_GIT_STATE.md`
- `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_SOURCE_INVENTORY.md`
- `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_ARCHITECTURE_DELTA.md`
- `docs/reports/milestone_7_8/task_7_8_4_r2/SOURCE_APPENDIX_01.md`
- `docs/reports/milestone_7_8/task_7_8_4_r2/TEST_APPENDIX_01.md`
- `docs/reports/milestone_7_8/task_7_8_4_r2/SHA256_MANIFEST.txt`

## Artifact: `TASK_7_8_4_R2_COMPLETION_REPORT.md`

````
# TASK 7.8.4-R2 - Completion Report

| Field | Value |
|-------|-------|
| Project | AI-ISO27001 |
| Milestone | 7.8 - Product Acceptance and Quality |
| Task | 7.8.4-R2 - Verification Architecture Integrity Remediation and Independent Re-verification |
| Branch | `feature/document-ingestion` |
| Initial HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Final HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Mode | Implementation + Verification + Audit Evidence |
| Task status | VERIFIED WITH LIMITATIONS |
| Acceptance | No independent acceptance decision is claimed by the implementer |

## 1. Summary

TASK 7.8.4-R2 remediates the Verification Architecture defects identified by the
TASK 7.8.4-R1 component review. Five source modules and four test modules were
changed. All five findings (F-784-01 to F-784-05) are closed and verified by
targeted tests. One residual limitation remains for declaration parsing of
non-TOML, non-requirements formats (F-784-06). Environment-blocked checks are
listed in section 8.

No commit, push, branch switch, reset, clean, checkout, restore, stash or
dependency installation was performed.

## 2. Workstream A - Regression classification and reconciliation

### A1. ErrorCategory normalization

Root cause: `RegressionSummary.collection_errors` and `setup_errors` compared
`error.category` with `is`, so the valid string values `"COLLECTION_ERROR"` and
`"SETUP_ERROR"` passed validation but were classified into neither group.

Changed behaviour: `normalize_error_category()` maps `ErrorCategory` members and
their exact string values to the corresponding member. `None`, unknown strings
and unsupported types normalize to `None` and produce an `invalid_category`
diagnostic. No unknown category is silently reclassified.

Changed files: `src/iso_assistant/verification/regression.py`,
`src/iso_assistant/verification/__init__.py`.

Tests: `tests/unit/verification/test_regression.py`
(`test_string_collection_category_classifies_like_enum`,
`test_string_setup_category_classifies_like_enum`,
`test_normalize_error_category_accepts_enum_and_exact_strings`,
`test_normalize_error_category_rejects_unknown_and_unsupported`,
`test_unknown_category_is_reported_and_not_reclassified`,
`test_missing_category_is_reported_and_not_reclassified`,
`test_unsupported_category_type_is_reported`).

Command: `python -m pytest tests/unit/verification -q --tb=short`
Exit code: 0. Result: 117 passed, 1 skipped.

### A2. Reconciliation invariants

`validate()` now enforces `counts.errors == len(collection_errors) + len(setup_errors)`
in addition to the existing record-count, skip-count and collected-count
invariants. A record with an invalid category therefore produces both
`invalid_category` and `category_count_mismatch` and is never dropped silently.

`reconcile()` continues to reject a `collected` argument that contradicts
`counts.collected` (`collected_argument_mismatch`) and never repairs input.

### A3. Test coverage

Added tests for string categories, normalization, duplicate node ids across
categories, duplicate skip ids across module-level and in-test groups, unknown,
missing and unsupported categories, and a string-category variant of the
historical fixture. The historical fixture still reconciles with 2030 collected,
1996 passed, 8 failed, 22 skipped, 27 errors, 19 collection errors, 8 setup
errors, 4 module-level skips and 18 in-test skips. The fixture validates the
arithmetic model only; it is not claimed to be an original pytest log.

## 3. Workstream B - Command serialization and secret redaction

Root cause: `CommandSpec.redact()` redacted only `argv`, while `render()`
includes `workdir`, so a secret in `workdir` survived serialization.

Changed behaviour: `redact()` now redacts every string field that participates in
`render()` (`argv` and `workdir`). The original frozen instance is not mutated.
`contains()` covers both fields. The argument-vector representation is preserved
and no shell execution was introduced.

Changed files: `src/iso_assistant/verification/commands.py`.
`result.py` already serialized the redacted command and redacted `workdir`,
`explanation`, `evidence_refs`, `limitations` and capability details; it was
re-verified without modification.

Tests: `tests/unit/verification/test_result.py`
(`test_secret_in_every_field_is_absent_from_whole_payload`,
`test_secret_only_in_workdir_is_redacted_in_command_and_workdir`,
`test_command_spec_redact_covers_workdir_without_mutating_original`,
`test_multiple_secrets_are_all_redacted`,
`test_empty_secret_list_leaves_payload_unchanged`,
`test_strings_without_secrets_are_not_redacted`).

Residual limitation: redaction applies only to the secrets explicitly supplied by
the caller. It is not a universal secret detector.

## 4. Workstream C - Capability detection and filesystem boundary

### C1. Declaration state model

Root cause: `DECLARED_NOT_INSTALLED` was returned whenever `declared_in` was set,
even when the declaration source was read and did not contain the package, and
even when the declaration could not be read at all.

Changed behaviour:

- `INSTALLED` - import spec found.
- `DECLARED_NOT_INSTALLED` - declaration confirmed, package not importable.
- `PACKAGE_NOT_DECLARED` - declaration source checked, package not found, or no
  declaration source specified.
- `UNKNOWN` - declaration could not be verified (no root, missing or unreadable
  file) or the capability kind is unsupported.

`declaration_verified` is `True` only for a confirmed declaration, `False` when a
source was checked and the package is absent, and `None` when verification was
impossible. A non-empty `declared_in` is never treated as proof.

### C2. Declaration parsing quality

`pyproject.toml` is parsed with the standard-library `tomllib` and dependency
names are extracted from `[project].dependencies`,
`[project].optional-dependencies`, `[dependency-groups]`,
`[tool.poetry].dependencies` and `[build-system].requires`, with PEP 503 name
normalization. `requirements*.txt` files are parsed line by line. Other formats
fall back to substring matching, which is documented as a residual limitation.
No dependency was added.

### C3. Path containment

`_artifact_candidate()` resolves both the project root and the candidate path
(following existing symlinks) and rejects any candidate that is not relative to
the root. Absolute paths outside the root and `..` traversals are rejected with
`UNKNOWN` and an explanatory detail. No current-working-directory fallback is
used and no filesystem mutation is performed.

### C4. Filesystem error classification

Artifact inspection uses `stat()` by default so that permission and access errors
are not silently converted to "absent". `FileNotFoundError` maps to
`ARTIFACT_ABSENT`; other `OSError` values map to `UNKNOWN`.

Changed files: `src/iso_assistant/verification/capabilities.py`.

Tests: `tests/unit/verification/test_capabilities.py` (declaration states,
missing/unreadable declaration, absolute inside/outside root, relative inside
root, `../` and `../../`, symlink escape when supported, access error, unknown
kind).

Residual limitation: the symlink escape test is skipped when the platform does
not support symlink creation (1 skipped in the targeted run).

## 5. Workstream D - Acceptance evaluator integrity

Root cause: a missing optional gate result was appended to `not_applicable`,
which asserted an explicit `NOT_APPLICABLE` that had not been established.

Changed behaviour: `AcceptanceDecision` gains `missing_optional`. A missing
optional result is reported there, never in `not_applicable`, and produces
`VERIFIED WITH LIMITATIONS` because optional coverage is incomplete. Explicit
`NOT_APPLICABLE` remains a distinct, reported state. Any non-satisfying optional
status (BLOCKED, NOT VERIFIED, PARTIAL, NOT AVAILABLE,
IMPLEMENTED - NOT FULLY VERIFIED, VERIFIED WITH LIMITATIONS) also yields
`VERIFIED WITH LIMITATIONS` and is listed with a reason. A mandatory
`NOT_APPLICABLE` still yields `NOT_VERIFIED`. Defensive invariants reject a
satisfying overall status that hides a missing or non-satisfying result.

Changed files: `src/iso_assistant/verification/evaluator.py`.

Tests: `tests/unit/verification/test_evaluator.py` (all eight optional statuses,
missing optional, explicit optional NOT_APPLICABLE, mandatory NOT_APPLICABLE,
unknown and duplicate gate ids, determinism, catalog ordering).

## 6. Workstream E - Cross-component contract review

Verified contracts:

1. All statuses come from the approved eight-token vocabulary.
2. `NOT_APPLICABLE` is never treated as successful execution.
3. Capability detection never promotes a gate to `VERIFIED`.
4. An exit code alone is never sufficient evidence.
5. `VERIFIED` requires execution, exit code 0 and evidence.
6. `VERIFIED WITH LIMITATIONS` requires execution, exit code 0, evidence and a
   concrete limitation.
7. `BLOCKED BY ENVIRONMENT` requires a root cause.
8. `NOT_APPLICABLE` requires `OUT_OF_SCOPE` and cannot be executed.
9. `NOT_VERIFIED` after execution requires a root cause.
10. Serialization does not disclose supplied secrets.
11. Regression counters cannot reconcile with incomplete records.
12. The evaluator cannot hide a negative mandatory result.
13. A missing result is not `NOT_APPLICABLE`.
14. Public exports match the implemented contracts (`normalize_error_category`
    added).

No unrelated subsystem was changed.

## 7. Verification results

| Gate | Command | Exit | Result |
|------|---------|------|--------|
| Targeted | `python -m pytest tests/unit/verification -q --tb=short` | 0 | 117 passed, 1 skipped |
| Unit | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider --continue-on-collection-errors` | 1 | 8 failed, 1701 passed, 12 skipped, 10 errors |
| Integration | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider --continue-on-collection-errors` | 1 | 412 passed, 11 skipped, 17 errors |
| Migrations | `python -m pytest tests/unit/test_migrations.py -q --tb=short` | 0 | 10 passed |
| Concurrency | `python -m pytest tests/integration/services/test_project_integrity.py -q --tb=short` | 0 | 7 passed |
| Full | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2113 passed, 23 skipped, 27 errors |
| Diff check | `git diff --check` | 0 | no whitespace errors |
| Ruff | `python -m ruff check ...` | 1 | BLOCKED BY ENVIRONMENT (`No module named ruff`) |

All 8 failures and all 27 errors are environment-caused: 8 failures and 19
collection errors are `ModuleNotFoundError: httpx`; 8 collection/setup errors are
`ModuleNotFoundError: streamlit`; 1 collection error is a missing repository
artifact (`docs/reports/evidence_05_6b_e2e_stabilization/harness.py`); 2
collection errors are missing repository modules
(`docs.reports.evidence_05_6b_e2e_stabilization`, `sqlite_evidence`). No
Verification Architecture test failed.

## 8. Environment blockers

- `httpx` is not installed although it is a declared runtime dependency.
- `streamlit` is not installed although it is a declared dependency.
- `ruff` is not installed.
- `docs/reports/evidence_05_6b_e2e_stabilization/` and `sqlite_evidence` are
  absent from the working tree.
- Browser E2E and UI AppTest execution are therefore BLOCKED BY ENVIRONMENT.
- BASELINE NOT AVAILABLE - attribution of the 8 failures and 27 errors to
  pre-existing conditions cannot be established from a controlled baseline; the
  classification above is based on the observed tracebacks only.

## 9. Git integrity

- Initial branch: `feature/document-ingestion`.
- Final branch: `feature/document-ingestion`.
- Initial HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.
- Final HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.
- No commit, push, branch switch or forbidden Git operation was performed.
- Tracked diff remains the pre-existing 40-file, +7314/-3812 working-tree change.
- New untracked files are the TASK 7.8.4-R2 report directory and its artifacts.

## 10. Appendix inventory

| Appendix | Contents |
|----------|----------|
| `SOURCE_APPENDIX_01.md` | Full text of the five changed source modules |
| `TEST_APPENDIX_01.md` | Full text of the four changed test modules |
| `TASK_7_8_4_R2_FINDINGS_REGISTER.md` | Findings, status and evidence |
| `TASK_7_8_4_R2_TEST_EVIDENCE.md` | Commands, exit codes and counters |
| `TASK_7_8_4_R2_GIT_STATE.md` | Initial and final Git state |
| `TASK_7_8_4_R2_SOURCE_INVENTORY.md` | Path, size, SHA-256 and change status |
| `TASK_7_8_4_R2_ARCHITECTURE_DELTA.md` | Contract changes |
| `SHA256_MANIFEST.txt` | SHA-256 for every artifact except the manifest and bundle |
| `TASK_7_8_4_R2_COMPLETE_AUDIT_BUNDLE.md` | Full audit bundle |

## 11. Residual limitations

- Declaration parsing for formats other than `pyproject.toml` and
  `requirements*.txt` uses substring matching.
- Redaction covers only caller-supplied secrets.
- The symlink containment test is skipped where symlinks are unsupported.
- Ruff, UI AppTest and browser E2E remain BLOCKED BY ENVIRONMENT.
- No independent acceptance decision is made in this report.
````

## Artifact: `TASK_7_8_4_R2_FINDINGS_REGISTER.md`

````
# TASK 7.8.4-R2 - Findings Register

| ID | Finding | Status | Evidence |
|----|---------|--------|----------|
| F-784-01 | `ErrorCategory` strings passed validation but were not classified (`is` comparison) | CLOSED | `regression.py::normalize_error_category`; `test_regression.py::test_string_collection_category_classifies_like_enum`, `test_string_setup_category_classifies_like_enum` |
| F-784-02 | `CommandSpec.workdir` was not redacted although `render()` includes it | CLOSED | `commands.py::redact`; `test_result.py::test_secret_only_in_workdir_is_redacted_in_command_and_workdir` |
| F-784-03 | `DECLARED_NOT_INSTALLED` returned for unverified or negative declarations | CLOSED | `capabilities.py::check_capability`; `test_capabilities.py::test_declaration_source_without_mention_is_package_not_declared`, `test_declaration_file_missing_is_unknown` |
| F-784-04 | Artifact paths could escape `project_root` via absolute paths or `..` | CLOSED | `capabilities.py::_artifact_candidate`; `test_capabilities.py::test_absolute_path_outside_root_is_rejected`, `test_parent_traversal_outside_root_is_rejected` |
| F-784-05 | Missing optional gate result became explicit `NOT_APPLICABLE` | CLOSED | `evaluator.py::AcceptanceDecision.missing_optional`; `test_evaluator.py::test_optional_gate_missing_is_not_not_applicable` |
| F-784-06 | Declaration check used substring matching and could produce false positives | CLOSED WITH LIMITATION | `capabilities.py::_toml_declares`, `_requirements_declares`; non-TOML/requirements formats fall back to substring matching (documented) |
| F-784-07 | Optional gate statuses were not all covered; negative optional results could be hidden | CLOSED | `evaluator.py` overall policy; `test_evaluator.py::test_optional_gate_status_policy` (8 statuses) |
| F-784-08 | Cross-component contract consistency (statuses, exports, evaluator, regression) | CLOSED | Section 6 of the completion report; `test_evaluator.py::test_unknown_gate_id_rejected`, `test_duplicate_gate_id_rejected` |
| AUDIT-05 | Missing error records could be read as zero errors | CLOSED | `regression.py::validate` (`error_count_mismatch`, `category_count_mismatch`); `test_regression.py::test_declared_errors_without_records_are_rejected` |
| AUDIT-12 | Evaluator could hide a negative mandatory result | CLOSED | `evaluator.py` defensive invariants; `test_evaluator.py::test_critical_failure_cannot_be_hidden` |
| AUDIT-16 | Mandatory `NOT_APPLICABLE` could be treated as satisfying | CLOSED | `evaluator.py` `mandatory_not_applicable` branch; `test_evaluator.py::test_mandatory_not_applicable_is_not_verified` |
| AUDIT-17 | Duplicate gate ids were not rejected | CLOSED | `evaluator.py::evaluate`; `test_evaluator.py::test_duplicate_gate_id_rejected` |
| AUDIT-18 | Unknown gate ids were not rejected | CLOSED | `evaluator.py::evaluate`; `test_evaluator.py::test_unknown_gate_id_rejected` |
| AUDIT-19 | Missing results were conflated with `NOT_APPLICABLE` | CLOSED | `evaluator.py::missing_optional`; `test_evaluator.py::test_optional_gate_missing_is_not_not_applicable` |

## Partially closed

| ID | Finding | Remaining work |
|----|---------|----------------|
| F-784-06 | Declaration parsing outside `pyproject.toml` and `requirements*.txt` | Substring fallback remains; accepted as a documented residual risk |

## Unresolved

| ID | Finding | Reason |
|----|---------|--------|
| ENV-01 | Ruff lint not executed | `ruff` is not installed; BLOCKED BY ENVIRONMENT |
| ENV-02 | UI AppTest and browser E2E not executed | `streamlit` and `playwright` are not installed; BLOCKED BY ENVIRONMENT |
| ENV-03 | Attribution of full-regression failures | BASELINE NOT AVAILABLE |

## Not verified

| Item | Reason |
|------|--------|
| Independent acceptance | Performed by a separate reviewer, not by the implementer |
| Git provenance of the pre-existing working tree | No pre-task baseline commit exists |
````

## Artifact: `TASK_7_8_4_R2_TEST_EVIDENCE.md`

````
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
````

## Artifact: `TASK_7_8_4_R2_GIT_STATE.md`

````
# TASK 7.8.4-R2 - Git State

## Initial state (captured before any change)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `git status --short` lines | 231 |
| Untracked files | 1342 |
| `git diff --stat` | 40 files changed, 7314 insertions(+), 3812 deletions(-) |

Tracked modifications and deletions at the start were the pre-existing
working-tree state (40 files). They were not created or altered by this task.

## Final state (captured after all changes)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `git status --short` lines | 231 |
| Untracked files | 1346 (at the time of measurement; the R2 report directory was still being populated) |
| `git diff --stat` | 40 files changed, 7314 insertions(+), 3812 deletions(-) |

## Changed files

### Source (modified)

| Path | Change |
|------|--------|
| `src/iso_assistant/verification/regression.py` | ErrorCategory normalization, category-count invariant, uncategorized errors |
| `src/iso_assistant/verification/commands.py` | Redact `workdir` in addition to `argv`; `contains` covers both |
| `src/iso_assistant/verification/capabilities.py` | Declaration state model, TOML/requirements parsing, path containment, stat-based inspection |
| `src/iso_assistant/verification/evaluator.py` | `missing_optional`, optional status policy, defensive invariants |
| `src/iso_assistant/verification/__init__.py` | Export `normalize_error_category` |

### Tests (modified)

| Path | Change |
|------|--------|
| `tests/unit/verification/test_regression.py` | Normalization, duplicate and invalid-category tests |
| `tests/unit/verification/test_result.py` | Whole-payload and workdir redaction tests |
| `tests/unit/verification/test_capabilities.py` | Declaration states, path containment, symlink and access-error tests |
| `tests/unit/verification/test_evaluator.py` | Optional status matrix, missing optional, negative input, deterministic order |

### New files

All files under `docs/reports/milestone_7_8/task_7_8_4_r2/`.

## Untracked-count difference

The initial untracked count was 1342 and the final measurement was 1346. The
difference is the newly created TASK 7.8.4-R2 report artifacts; no tracked file
was added to the index and no commit was created. The `git status --short` line
count stayed at 231 because the new report directory is a single untracked
directory entry.

## Prohibited operations

No `git reset`, `git clean`, `git checkout`, `git restore`, `git stash`, branch
switch, commit or push was performed. No dependency was installed and no
environment configuration was changed for test purposes.

## Baseline note

BASELINE NOT AVAILABLE - there is no pre-task baseline commit for the
pre-existing working tree, so attribution of the 8 failures and 27 errors to
pre-existing conditions cannot be established from Git alone.
````

## Artifact: `TASK_7_8_4_R2_SOURCE_INVENTORY.md`

````
# TASK 7.8.4-R2 - Source Inventory

| ID | Repository-relative path | Status | Bytes | SHA-256 | Purpose |
|----|--------------------------|--------|------:|---------|---------|
| S1 | `src/iso_assistant/verification/regression.py` | modified | 10308 | `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E` | ErrorCategory normalization, category-count invariant, uncategorized errors |
| S2 | `src/iso_assistant/verification/commands.py` | modified | 2250 | `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149` | Redact workdir in addition to argv; contains covers both fields |
| S3 | `src/iso_assistant/verification/capabilities.py` | modified | 12376 | `3852B32570452D1FD30C3E58C3452D29523FFC5986F432528145103C8AD42B76` | Declaration state model, TOML/requirements parsing, path containment, stat inspection |
| S4 | `src/iso_assistant/verification/evaluator.py` | modified | 7299 | `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281` | missing_optional, optional status policy, defensive invariants |
| S5 | `src/iso_assistant/verification/__init__.py` | modified | 2499 | `0D03EF2E25F85EC2AC33B45C1F71888BFDE0F27D20651750B34819B39DE91800` | Export normalize_error_category |
| T1 | `tests/unit/verification/test_regression.py` | modified | 14732 | `8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213` | Normalization, duplicate and invalid-category tests |
| T2 | `tests/unit/verification/test_result.py` | modified | 8076 | `AF8A6031E30EB8B361C8510D77EECF31B1472EF542886DACF7DAF555C628F29E` | Whole-payload and workdir redaction tests |
| T3 | `tests/unit/verification/test_capabilities.py` | modified | 8610 | `3CB08F789B3BFD207B119A5FC4005B1011758A9F819DED801EE793BFE87D2D2C` | Declaration states, path containment, symlink and access-error tests |
| T4 | `tests/unit/verification/test_evaluator.py` | modified | 9108 | `EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520` | Optional status matrix, missing optional, negative input, deterministic order |

All source and test files are untracked in Git (the verification package was created in TASK 7.8.4 and never committed).
````

## Artifact: `TASK_7_8_4_R2_ARCHITECTURE_DELTA.md`

````
# TASK 7.8.4-R2 - Verification Architecture Delta

This document records contract changes relative to TASK 7.8.4 / 7.8.4-R1. It does
not replace the existing architecture document.

## 1. Error classification

- `normalize_error_category(value)` is the single normalization entry point.
- `ErrorCategory` members and their exact string values are valid.
- `None`, unknown strings and unsupported types are invalid and produce
  `invalid_category`; they are never reclassified.
- `RegressionSummary.collection_errors`, `setup_errors` and
  `uncategorized_errors` partition the error records.
- `validate()` enforces `errors == collection + setup` in addition to the
  record-count invariant.

## 2. Command redaction

- Redaction covers every string field that appears in `render()`: `argv` and
  `workdir`.
- `CommandSpec` remains an immutable argument vector; no shell is used.
- Redaction applies only to caller-supplied secrets.

## 3. Capability detection

### Declaration states

| State | Meaning | `declaration_verified` |
|-------|---------|------------------------|
| `INSTALLED` | import spec found | not applicable |
| `DECLARED_NOT_INSTALLED` | declaration confirmed, not importable | `True` |
| `PACKAGE_NOT_DECLARED` | source checked and package absent, or no source | `False` |
| `UNKNOWN` | declaration unverifiable or unsupported kind | `None` |

### Declaration parsing

- `pyproject.toml`: `tomllib` with PEP 503 normalization.
- `requirements*.txt`: line parser.
- Other formats: substring fallback (documented residual risk).

### Artifact paths

- Root and candidate are resolved before a containment check.
- Absolute paths and `..` outside the root are rejected with `UNKNOWN`.
- No current-working-directory fallback.
- `stat()` is used so access errors are not reported as absence.

## 4. Acceptance evaluation

- `AcceptanceDecision.missing_optional` lists optional gates with no result.
- A missing optional result is never `NOT_APPLICABLE`.
- Missing optional results and non-satisfying optional statuses produce
  `VERIFIED WITH LIMITATIONS`.
- Mandatory `NOT_APPLICABLE` produces `NOT_VERIFIED`.
- Defensive invariants reject a satisfying overall status that hides a missing or
  non-satisfying result.

## 5. Public exports

`iso_assistant.verification` additionally exports `normalize_error_category`.
````

## Artifact: `SOURCE_APPENDIX_01.md`

````
# TASK 7.8.4-R2 - Source Appendix 01

Full text of every created or modified source file.

## S1 - `src/iso_assistant/verification/regression.py`

- Repository-relative path: `src/iso_assistant/verification/regression.py`
- Status: modified
- Git state: untracked
- Size: 10308 bytes
- SHA-256: `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E`
- Purpose: ErrorCategory normalization, category-count invariant, uncategorized errors

```python
"""Full-regression result classification and count reconciliation.

Count semantics (all fields are technical counts, never evidence statuses):

- ``passed``: collected test items that passed.
- ``failed``: collected test items that failed.
- ``skipped``: collected test items skipped in-test, plus module-level skipped
  modules (each module-level skip contributes exactly one skipped outcome).
- ``errors``: collection errors plus setup/runtime errors.
- ``deselected``: collected items removed by selection options.
- ``collected``: collected test items. A collection error is not a collected
  item; a setup error is associated with a collected item.

Required invariants, enforced by :meth:`RegressionSummary.validate` and
:func:`reconcile`::

    counts.errors   == len(collection_errors) + len(setup_errors)
    counts.skipped  == len(module_level_skips) + len(in_test_skips)
    counts.collected == counts.passed + counts.failed
                        + len(in_test_skips) + len(setup_errors)

Contradictory or incomplete input is never repaired. It produces an explicit
failed reconciliation with diagnostic details.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from iso_assistant.verification.result import TestCounts

_SUMMARY_PATTERNS = {
    "passed": re.compile(r"(\d+) passed"),
    "failed": re.compile(r"(\d+) failed"),
    "skipped": re.compile(r"(\d+) skipped"),
    "errors": re.compile(r"(\d+) errors?"),
    "deselected": re.compile(r"(\d+) deselected"),
}


class ErrorCategory(str, Enum):
    """Category of a pytest error entry."""

    COLLECTION_ERROR = "COLLECTION_ERROR"
    SETUP_ERROR = "SETUP_ERROR"


class SkipKind(str, Enum):
    """Kind of skip."""

    MODULE_LEVEL = "MODULE_LEVEL"
    IN_TEST = "IN_TEST"


def normalize_error_category(category: object) -> ErrorCategory | None:
    """Normalize a category value to an :class:`ErrorCategory`.

    ``ErrorCategory`` members and their exact string values normalize to the
    corresponding member. ``None``, unknown strings and unsupported types
    normalize to ``None`` and are reported as invalid by
    :meth:`RegressionSummary.validate`; they are never silently reclassified.
    """

    if isinstance(category, ErrorCategory):
        return category
    if isinstance(category, str):
        try:
            return ErrorCategory(category)
        except ValueError:
            return None
    return None


@dataclass(frozen=True)
class ErrorRecord:
    """One error entry with its category and cause.

    Construction is permissive so that callers can build an inconsistent
    summary and have :func:`reconcile` reject it with diagnostics.
    """

    node_id: str
    category: ErrorCategory | str | None
    cause: str

    def to_dict(self) -> dict[str, str]:
        category = self.category.value if isinstance(self.category, ErrorCategory) else str(self.category)
        return {"node_id": self.node_id, "category": category, "cause": self.cause}


@dataclass(frozen=True)
class RegressionSummary:
    """Technical regression counts plus classified errors and skips."""

    counts: TestCounts
    errors: tuple[ErrorRecord, ...] = ()
    module_level_skips: tuple[str, ...] = ()
    in_test_skips: tuple[str, ...] = ()

    @property
    def collection_errors(self) -> tuple[ErrorRecord, ...]:
        return tuple(
            error
            for error in self.errors
            if normalize_error_category(error.category) is ErrorCategory.COLLECTION_ERROR
        )

    @property
    def setup_errors(self) -> tuple[ErrorRecord, ...]:
        return tuple(
            error
            for error in self.errors
            if normalize_error_category(error.category) is ErrorCategory.SETUP_ERROR
        )

    @property
    def uncategorized_errors(self) -> tuple[ErrorRecord, ...]:
        """Errors whose category is missing, unknown or of an unsupported type."""

        return tuple(
            error for error in self.errors if normalize_error_category(error.category) is None
        )

    def validate(self) -> tuple[str, ...]:
        """Return diagnostics for every violated invariant (empty when valid)."""

        diagnostics: list[str] = []
        counts = self.counts

        if counts.errors != len(self.errors):
            diagnostics.append(
                f"error_count_mismatch: declared={counts.errors} records={len(self.errors)}"
            )

        collection = len(self.collection_errors)
        setup = len(self.setup_errors)
        if counts.errors != collection + setup:
            diagnostics.append(
                "category_count_mismatch: "
                f"declared={counts.errors} collection={collection} setup={setup}"
            )

        if counts.skipped != len(self.module_level_skips) + len(self.in_test_skips):
            diagnostics.append(
                "skip_count_mismatch: "
                f"declared={counts.skipped} "
                f"module={len(self.module_level_skips)} "
                f"in_test={len(self.in_test_skips)}"
            )

        in_test = len(self.in_test_skips)
        expected_collected = counts.passed + counts.failed + in_test + setup
        if counts.collected != expected_collected:
            diagnostics.append(
                "collected_count_mismatch: "
                f"declared={counts.collected} expected={expected_collected}"
            )

        seen_errors: set[str] = set()
        for error in self.errors:
            if not error.node_id:
                diagnostics.append("invalid_error: empty node_id")
            if normalize_error_category(error.category) is None:
                diagnostics.append(
                    f"invalid_category: {error.node_id!r} -> {error.category!r}"
                )
            if error.node_id in seen_errors:
                diagnostics.append(f"duplicate_error_id: {error.node_id}")
            seen_errors.add(error.node_id)

        seen_skips: set[str] = set()
        for skip in (*self.module_level_skips, *self.in_test_skips):
            if not skip:
                diagnostics.append("invalid_skip: empty identifier")
            if skip in seen_skips:
                diagnostics.append(f"duplicate_skip_id: {skip}")
            seen_skips.add(skip)

        if counts.errors == 0 and self.errors:
            diagnostics.append("unexpected_error_records: declared zero errors")
        if counts.skipped == 0 and (self.module_level_skips or self.in_test_skips):
            diagnostics.append("unexpected_skip_records: declared zero skips")

        return tuple(diagnostics)

    def to_dict(self) -> dict[str, object]:
        return {
            "counts": self.counts.to_dict(),
            "collection_errors": len(self.collection_errors),
            "setup_errors": len(self.setup_errors),
            "uncategorized_errors": len(self.uncategorized_errors),
            "module_level_skips": len(self.module_level_skips),
            "in_test_skips": len(self.in_test_skips),
            "errors": [error.to_dict() for error in self.errors],
            "diagnostics": list(self.validate()),
        }


@dataclass(frozen=True)
class Reconciliation:
    """Arithmetic reconciliation of collected items and outcomes."""

    collected: int
    outcomes: int
    module_level_skips: int
    setup_errors: int
    collection_errors: int
    accounted: int
    difference: int
    expected_difference: int
    diagnostics: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return (
            not self.diagnostics
            and self.accounted == self.collected
            and self.difference == self.expected_difference
        )

    @property
    def balanced(self) -> bool:
        """Backward-compatible alias for :attr:`ok`."""

        return self.ok

    def to_dict(self) -> dict[str, object]:
        return {
            "collected": self.collected,
            "outcomes": self.outcomes,
            "module_level_skips": self.module_level_skips,
            "setup_errors": self.setup_errors,
            "collection_errors": self.collection_errors,
            "accounted": self.accounted,
            "difference": self.difference,
            "expected_difference": self.expected_difference,
            "diagnostics": list(self.diagnostics),
            "ok": self.ok,
        }


def parse_summary_line(line: str) -> TestCounts | None:
    """Parse a pytest summary line into technical counts."""

    if not any(token in line for token in ("passed", "failed", "error", "skipped")):
        return None
    counts = {}
    for field, pattern in _SUMMARY_PATTERNS.items():
        match = pattern.search(line)
        counts[field] = int(match.group(1)) if match else 0
    if not any(counts.values()):
        return None
    return TestCounts(**counts)


def classify_error(
    node_id: str,
    cause: str,
    *,
    category: ErrorCategory | str | None = ErrorCategory.COLLECTION_ERROR,
) -> ErrorRecord:
    return ErrorRecord(node_id=node_id, category=category, cause=cause)


def reconcile(summary: RegressionSummary, *, collected: int | None = None) -> Reconciliation:
    """Reconcile collected items against outcomes, skips and setup errors.

    Never repairs contradictory input; returns diagnostics instead.
    """

    counts = summary.counts
    diagnostics = list(summary.validate())

    declared_collected = counts.collected if collected is None else collected
    if collected is not None and collected != counts.collected:
        diagnostics.append(
            f"collected_argument_mismatch: argument={collected} counts={counts.collected}"
        )

    in_test = len(summary.in_test_skips)
    setup = len(summary.setup_errors)
    module = len(summary.module_level_skips)
    accounted = counts.passed + counts.failed + in_test + setup
    difference = declared_collected - counts.outcomes
    expected = setup - module

    return Reconciliation(
        collected=declared_collected,
        outcomes=counts.outcomes,
        module_level_skips=module,
        setup_errors=setup,
        collection_errors=len(summary.collection_errors),
        accounted=accounted,
        difference=difference,
        expected_difference=expected,
        diagnostics=tuple(diagnostics),
    )
```python

## S2 - `src/iso_assistant/verification/commands.py`

- Repository-relative path: `src/iso_assistant/verification/commands.py`
- Status: modified
- Git state: untracked
- Size: 2250 bytes
- SHA-256: `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149`
- Purpose: Redact workdir in addition to argv; contains covers both fields

```python
"""Safe, non-shell command representation for verification gates.

Commands are stored as an argument vector and are never executed through a
shell. This prevents user-controlled command construction and makes redaction
of sensitive arguments deterministic.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterable
from dataclasses import dataclass, replace

REDACTED = "***REDACTED***"


@dataclass(frozen=True)
class CommandSpec:
    """An executable invocation represented as an argument vector."""

    argv: tuple[str, ...]
    workdir: str | None = None

    def __post_init__(self) -> None:
        if not self.argv:
            raise ValueError("CommandSpec requires at least one argument")
        if any(not isinstance(part, str) or part == "" for part in self.argv):
            raise ValueError("CommandSpec arguments must be non-empty strings")
        if self.workdir is not None and self.workdir == "":
            raise ValueError("CommandSpec workdir must be non-empty when provided")

    def render(self) -> str:
        """Return a human-readable, shell-quoted rendering (never executed)."""

        rendered = shlex.join(self.argv)
        if self.workdir:
            return f"{rendered} (workdir={self.workdir})"
        return rendered

    def redact(self, secrets: Iterable[str]) -> CommandSpec:
        """Return a copy with sensitive values replaced in every output field.

        Redaction covers both ``argv`` and ``workdir`` because both appear in
        :meth:`render`. The original immutable instance is never mutated.
        """

        needles = tuple(secret for secret in secrets if secret)
        if not needles:
            return self

        def _redact(value: str) -> str:
            return REDACTED if any(needle in value for needle in needles) else value

        redacted_argv = tuple(_redact(part) for part in self.argv)
        redacted_workdir = _redact(self.workdir) if self.workdir else self.workdir
        return replace(self, argv=redacted_argv, workdir=redacted_workdir)

    def contains(self, needle: str) -> bool:
        if any(needle in part for part in self.argv):
            return True
        return bool(self.workdir) and needle in self.workdir
```python

## S3 - `src/iso_assistant/verification/capabilities.py`

- Repository-relative path: `src/iso_assistant/verification/capabilities.py`
- Status: modified
- Git state: untracked
- Size: 12376 bytes
- SHA-256: `3852B32570452D1FD30C3E58C3452D29523FFC5986F432528145103C8AD42B76`
- Purpose: Declaration state model, TOML/requirements parsing, path containment, stat inspection

```python
"""Environment capability detection for verification gates.

Detection is strictly read-only: it inspects import specs, executable lookup and
file existence. It never installs packages, downloads browsers or mutates the
environment. Package declaration is never treated as package installation, and
a non-empty ``declared_in`` string is never treated as proof of declaration.

Filesystem checks are anchored to an explicit ``project_root``. When no root is
supplied, artifact checks return ``UNKNOWN`` instead of falling back to the
process current working directory.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from iso_assistant.verification.catalog import (
    CapabilityKind,
    CapabilityRequirement,
    GateCatalog,
    GateDefinition,
    DEFAULT_CATALOG,
)


class CapabilityState(str, Enum):
    """Outcome of a single capability probe."""

    INSTALLED = "INSTALLED"
    DECLARED_NOT_INSTALLED = "DECLARED_NOT_INSTALLED"
    PACKAGE_NOT_DECLARED = "PACKAGE_NOT_DECLARED"
    EXECUTABLE_PRESENT = "EXECUTABLE_PRESENT"
    EXECUTABLE_MISSING = "EXECUTABLE_MISSING"
    ARTIFACT_PRESENT = "ARTIFACT_PRESENT"
    ARTIFACT_ABSENT = "ARTIFACT_ABSENT"
    UNKNOWN = "UNKNOWN"


SATISFIED_STATES: frozenset[CapabilityState] = frozenset(
    {
        CapabilityState.INSTALLED,
        CapabilityState.EXECUTABLE_PRESENT,
        CapabilityState.ARTIFACT_PRESENT,
    }
)


@dataclass(frozen=True)
class CapabilityCheck:
    """Result of probing one requirement.

    ``declaration_verified`` is ``True`` when the declaration source was read
    and mentions the requirement, ``False`` when it was read and does not, and
    ``None`` when declaration could not be verified.
    """

    requirement: CapabilityRequirement
    state: CapabilityState
    detail: str = ""
    declaration_verified: bool | None = None

    @property
    def satisfied(self) -> bool:
        return self.state in SATISFIED_STATES

    @property
    def blocking(self) -> bool:
        return self.requirement.required and not self.satisfied


@dataclass(frozen=True)
class CapabilityReport:
    """Capability assessment for one gate."""

    gate_id: str
    checks: tuple[CapabilityCheck, ...]

    @property
    def all_satisfied(self) -> bool:
        return all(check.satisfied for check in self.checks if check.requirement.required)

    @property
    def blocking_checks(self) -> tuple[CapabilityCheck, ...]:
        return tuple(check for check in self.checks if check.blocking)

    @property
    def is_blocked(self) -> bool:
        return bool(self.blocking_checks)


_REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def normalize_package_name(name: str) -> str:
    """Normalize a distribution name per PEP 503."""

    return re.sub(r"[-_.]+", "-", name).lower()


def _requirement_name(entry: object) -> str | None:
    """Extract the distribution name from a requirement specifier string."""

    if not isinstance(entry, str):
        return None
    match = _REQUIREMENT_NAME.match(entry)
    return normalize_package_name(match.group(1)) if match else None


def _toml_declares(text: str, name: str) -> bool:
    """Return whether a parsed ``pyproject.toml`` declares ``name``."""

    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return False

    names: set[str] = set()
    project = data.get("project") or {}
    for entry in project.get("dependencies") or []:
        parsed = _requirement_name(entry)
        if parsed:
            names.add(parsed)
    for group in (project.get("optional-dependencies") or {}).values():
        for entry in group or []:
            parsed = _requirement_name(entry)
            if parsed:
                names.add(parsed)
    for group in (data.get("dependency-groups") or {}).values():
        for entry in group or []:
            parsed = _requirement_name(entry)
            if parsed:
                names.add(parsed)
    poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
    for key in poetry:
        names.add(normalize_package_name(str(key)))
    build_system = data.get("build-system") or {}
    for entry in build_system.get("requires") or []:
        parsed = _requirement_name(entry)
        if parsed:
            names.add(parsed)
    return normalize_package_name(name) in names


def _requirements_declares(text: str, name: str) -> bool:
    """Return whether a ``requirements.txt``-style file declares ``name``."""

    target = normalize_package_name(name)
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        parsed = _requirement_name(line)
        if parsed == target:
            return True
    return False


def _declaration_mentions(
    project_root: Path | None, declared_in: str | None, name: str
) -> tuple[bool | None, str]:
    """Return whether the declaration source declares ``name`` and how it was read.

    The second element describes the verification method. ``None`` means the
    declaration could not be verified (no root, missing or unreadable file).
    A non-empty ``declared_in`` alone is never proof.
    """

    if not declared_in or project_root is None:
        return None, "no declaration source"
    candidate = project_root / declared_in
    try:
        if not candidate.is_file():
            return None, "declaration file missing"
        text = candidate.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, f"declaration unreadable ({type(exc).__name__})"

    suffix = Path(declared_in).name.lower()
    if suffix == "pyproject.toml":
        return _toml_declares(text, name), "pyproject.toml (tomllib)"
    if suffix.endswith(".txt") or "requirements" in suffix:
        return _requirements_declares(text, name), f"{suffix} (requirement parser)"
    return name in text, f"{suffix} (substring fallback)"


def _artifact_candidate(project_root: Path, name: str) -> tuple[Path | None, str]:
    """Resolve ``name`` inside ``project_root`` or explain why it escapes.

    Both the root and the candidate are resolved (following existing symlinks)
    before a containment check. Absolute paths and ``..`` segments that leave
    the root are rejected.
    """

    try:
        root = project_root.resolve(strict=False)
    except OSError as exc:
        return None, f"project root could not be resolved: {type(exc).__name__}"
    raw = Path(name)
    try:
        candidate = (
            raw.resolve(strict=False)
            if raw.is_absolute()
            else (root / raw).resolve(strict=False)
        )
    except OSError as exc:
        return None, f"path could not be resolved: {type(exc).__name__}"
    try:
        candidate.relative_to(root)
    except ValueError:
        return None, "path escapes project root"
    return candidate, ""


def check_capability(
    requirement: CapabilityRequirement,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> CapabilityCheck:
    """Probe one requirement without modifying the environment."""

    find_spec = finder or importlib.util.find_spec
    which_path = which or shutil.which
    path_exists = exists

    if requirement.kind is CapabilityKind.PYTHON_PACKAGE:
        try:
            spec = find_spec(requirement.name)
        except (ImportError, ValueError):
            spec = None
        if spec is not None:
            return CapabilityCheck(requirement, CapabilityState.INSTALLED, "import spec found")
        if not requirement.declared_in:
            return CapabilityCheck(
                requirement,
                CapabilityState.PACKAGE_NOT_DECLARED,
                "not importable and no declaration source specified",
                declaration_verified=False,
            )
        verified, method = _declaration_mentions(
            project_root, requirement.declared_in, requirement.name
        )
        if verified is True:
            return CapabilityCheck(
                requirement,
                CapabilityState.DECLARED_NOT_INSTALLED,
                f"declared in {requirement.declared_in} ({method}) but not importable",
                declaration_verified=True,
            )
        if verified is False:
            return CapabilityCheck(
                requirement,
                CapabilityState.PACKAGE_NOT_DECLARED,
                f"declaration source checked ({method}); package not declared",
                declaration_verified=False,
            )
        return CapabilityCheck(
            requirement,
            CapabilityState.UNKNOWN,
            f"declaration could not be verified ({method})",
            declaration_verified=None,
        )

    if requirement.kind is CapabilityKind.EXECUTABLE:
        if which_path(requirement.name):
            return CapabilityCheck(
                requirement, CapabilityState.EXECUTABLE_PRESENT, "found on PATH"
            )
        return CapabilityCheck(
            requirement, CapabilityState.EXECUTABLE_MISSING, "not found on PATH"
        )

    if requirement.kind is CapabilityKind.REPOSITORY_ARTIFACT:
        if project_root is None:
            return CapabilityCheck(
                requirement,
                CapabilityState.UNKNOWN,
                "project root not provided; refusing current-working-directory fallback",
            )
        candidate, problem = _artifact_candidate(project_root, requirement.name)
        if candidate is None:
            return CapabilityCheck(requirement, CapabilityState.UNKNOWN, problem)
        try:
            if path_exists is not None:
                present = path_exists(str(candidate))
            else:
                candidate.stat()
                present = True
        except FileNotFoundError:
            return CapabilityCheck(
                requirement, CapabilityState.ARTIFACT_ABSENT, "path does not exist"
            )
        except OSError as exc:
            return CapabilityCheck(
                requirement,
                CapabilityState.UNKNOWN,
                f"path could not be inspected: {type(exc).__name__}",
            )
        if present:
            return CapabilityCheck(
                requirement, CapabilityState.ARTIFACT_PRESENT, "path exists"
            )
        return CapabilityCheck(
            requirement, CapabilityState.ARTIFACT_ABSENT, "path does not exist"
        )

    return CapabilityCheck(requirement, CapabilityState.UNKNOWN, "unsupported kind")


def detect_gate_capability(
    gate: GateDefinition,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> CapabilityReport:
    checks = tuple(
        check_capability(
            requirement,
            project_root=project_root,
            finder=finder,
            which=which,
            exists=exists,
        )
        for requirement in gate.required_capabilities
    )
    return CapabilityReport(gate_id=gate.gate_id, checks=checks)


def detect_all(
    catalog: GateCatalog = DEFAULT_CATALOG,
    *,
    project_root: Path | None = None,
    finder: Callable[[str], object] | None = None,
    which: Callable[[str], str | None] = None,
    exists: Callable[[str], bool] | None = None,
) -> tuple[CapabilityReport, ...]:
    return tuple(
        detect_gate_capability(
            gate,
            project_root=project_root,
            finder=finder,
            which=which,
            exists=exists,
        )
        for gate in catalog
    )


def blocking_summary(reports: Iterable[CapabilityReport]) -> tuple[str, ...]:
    """Return human-readable blocking reasons across reports."""

    reasons: list[str] = []
    for report in reports:
        for check in report.blocking_checks:
            reasons.append(
                f"{report.gate_id}: {check.requirement.name} -> {check.state.value}"
            )
    return tuple(reasons)
```python

## S4 - `src/iso_assistant/verification/evaluator.py`

- Repository-relative path: `src/iso_assistant/verification/evaluator.py`
- Status: modified
- Git state: untracked
- Size: 7299 bytes
- SHA-256: `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281`
- Purpose: missing_optional, optional status policy, defensive invariants

```python
"""Deterministic milestone acceptance evaluation.

The evaluator reports an overall status without hiding individual gate
statuses. It never invents a numeric score and never treats an unexecuted
mandatory gate as passed.

A missing optional result is reported as ``missing_optional`` and is never
silently converted into an explicit ``NOT_APPLICABLE``. Because optional
coverage is then incomplete, the overall status becomes
``VERIFIED WITH LIMITATIONS`` rather than ``VERIFIED``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from iso_assistant.verification.catalog import DEFAULT_CATALOG, GateCatalog
from iso_assistant.verification.result import GateResult
from iso_assistant.verification.status import (
    EvidenceStatus,
    SATISFYING_STATUSES,
)


@dataclass(frozen=True)
class AcceptanceDecision:
    """Overall decision plus the per-status gate breakdown."""

    overall: EvidenceStatus
    verified: tuple[str, ...]
    verified_with_limitations: tuple[str, ...]
    blocked: tuple[str, ...]
    unverified: tuple[str, ...]
    partial: tuple[str, ...]
    not_applicable: tuple[str, ...]
    missing_optional: tuple[str, ...]
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "overall": self.overall.value,
            "verified": list(self.verified),
            "verified_with_limitations": list(self.verified_with_limitations),
            "blocked": list(self.blocked),
            "unverified": list(self.unverified),
            "partial": list(self.partial),
            "not_applicable": list(self.not_applicable),
            "missing_optional": list(self.missing_optional),
            "reasons": list(self.reasons),
        }


def evaluate(
    results: Iterable[GateResult],
    catalog: GateCatalog = DEFAULT_CATALOG,
) -> AcceptanceDecision:
    """Evaluate a set of gate results against the catalog."""

    by_id: dict[str, GateResult] = {}
    for result in results:
        if result.gate_id in by_id:
            raise ValueError(f"Duplicate gate result: {result.gate_id}")
        if result.gate_id not in set(catalog.ids()):
            raise ValueError(f"Unknown gate id: {result.gate_id}")
        by_id[result.gate_id] = result

    verified: list[str] = []
    verified_with_limitations: list[str] = []
    blocked: list[str] = []
    unverified: list[str] = []
    partial: list[str] = []
    not_applicable: list[str] = []
    missing_optional: list[str] = []
    reasons: list[str] = []

    for gate in catalog:
        result = by_id.get(gate.gate_id)
        if result is None:
            if gate.mandatory:
                unverified.append(gate.gate_id)
                reasons.append(f"{gate.gate_id}: no execution evidence (mandatory)")
            else:
                missing_optional.append(gate.gate_id)
                reasons.append(
                    f"{gate.gate_id}: no result provided "
                    "(optional; not treated as NOT APPLICABLE)"
                )
            continue

        status = result.status
        if status is EvidenceStatus.VERIFIED:
            verified.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: verified")
        elif status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
            verified_with_limitations.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: verified with limitations")
        elif status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT:
            blocked.append(gate.gate_id)
            reasons.append(
                f"{gate.gate_id}: blocked by environment ({result.root_cause.value})"
            )
        elif status is EvidenceStatus.PARTIAL:
            partial.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: partial coverage")
        elif status is EvidenceStatus.NOT_APPLICABLE:
            not_applicable.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: not applicable (out of scope)")
        else:
            unverified.append(gate.gate_id)
            reasons.append(f"{gate.gate_id}: {status.value}")

    mandatory_ids = [gate.gate_id for gate in catalog if gate.mandatory]
    mandatory_unverified = [gid for gid in unverified if gid in mandatory_ids]
    mandatory_partial = [gid for gid in partial if gid in mandatory_ids]
    mandatory_blocked = [gid for gid in blocked if gid in mandatory_ids]
    mandatory_not_applicable = [gid for gid in not_applicable if gid in mandatory_ids]
    mandatory_missing_optional = [gid for gid in missing_optional if gid in mandatory_ids]

    if mandatory_unverified or mandatory_partial or mandatory_not_applicable:
        overall = EvidenceStatus.NOT_VERIFIED
        reasons.append("overall: mandatory gate(s) not verified")
    elif mandatory_blocked:
        overall = EvidenceStatus.BLOCKED_BY_ENVIRONMENT
        reasons.append("overall: mandatory gate(s) blocked by environment")
    elif verified_with_limitations or blocked or missing_optional or unverified or partial:
        overall = EvidenceStatus.VERIFIED_WITH_LIMITATIONS
        reasons.append("overall: all mandatory gates satisfied with limitations")
        if missing_optional:
            reasons.append(
                "overall: optional gate result(s) missing (coverage limitation)"
            )
        if unverified or partial:
            reasons.append(
                "overall: optional gate(s) not fully verified (coverage limitation)"
            )
    else:
        overall = EvidenceStatus.VERIFIED
        reasons.append("overall: all mandatory gates verified")

    # Defensive invariants: a satisfying status is never produced while a
    # mandatory gate is in a non-satisfying state, and a missing optional result
    # never becomes an explicit NOT_APPLICABLE.
    if overall in SATISFYING_STATUSES and overall is not EvidenceStatus.NOT_APPLICABLE:
        if mandatory_unverified or mandatory_partial or mandatory_not_applicable:
            raise AssertionError("evaluator produced a satisfying status incorrectly")
        if mandatory_missing_optional:
            raise AssertionError("evaluator hid a missing mandatory result")
    if overall is EvidenceStatus.VERIFIED and mandatory_blocked:
        raise AssertionError("evaluator hid a blocked mandatory gate")
    if mandatory_unverified and overall is EvidenceStatus.VERIFIED:
        raise AssertionError("evaluator hid an unverified mandatory gate")
    if overall is EvidenceStatus.VERIFIED and missing_optional:
        raise AssertionError("evaluator hid a missing optional result")
    if overall is EvidenceStatus.VERIFIED and (unverified or partial):
        raise AssertionError("evaluator hid a non-satisfying optional result")
    if set(missing_optional) & set(not_applicable):
        raise AssertionError("missing optional result was misreported as NOT APPLICABLE")

    return AcceptanceDecision(
        overall=overall,
        verified=tuple(verified),
        verified_with_limitations=tuple(verified_with_limitations),
        blocked=tuple(blocked),
        unverified=tuple(unverified),
        partial=tuple(partial),
        not_applicable=tuple(not_applicable),
        missing_optional=tuple(missing_optional),
        reasons=tuple(reasons),
    )
```python

## S5 - `src/iso_assistant/verification/__init__.py`

- Repository-relative path: `src/iso_assistant/verification/__init__.py`
- Status: modified
- Git state: untracked
- Size: 2499 bytes
- SHA-256: `0D03EF2E25F85EC2AC33B45C1F71888BFDE0F27D20651750B34819B39DE91800`
- Purpose: Export normalize_error_category

```python
"""Unified verification architecture for AI-ISO27001.

Components:

- :mod:`status` — the eight approved evidence statuses and root causes.
- :mod:`commands` — safe, non-shell command representation.
- :mod:`catalog` — the canonical G1–G9 gate registry.
- :mod:`capabilities` — read-only environment capability detection.
- :mod:`result` — the structured gate result contract.
- :mod:`classifier` — the central status-classification policy.
- :mod:`evaluator` — deterministic milestone acceptance evaluation.
- :mod:`regression` — full-regression classification and reconciliation.

The architecture produces structured, serializable results. Persistent
traceability and audit storage are out of scope and belong to TASK 7.8.5.
"""

from __future__ import annotations

from iso_assistant.verification.capabilities import (
    CapabilityCheck,
    CapabilityReport,
    CapabilityState,
    check_capability,
    detect_all,
    detect_gate_capability,
)
from iso_assistant.verification.catalog import (
    DEFAULT_CATALOG,
    CapabilityKind,
    CapabilityRequirement,
    GateCatalog,
    GateDefinition,
    build_default_catalog,
)
from iso_assistant.verification.classifier import (
    classify,
    classify_capability_only,
    infer_root_cause,
)
from iso_assistant.verification.commands import CommandSpec
from iso_assistant.verification.evaluator import AcceptanceDecision, evaluate
from iso_assistant.verification.regression import (
    ErrorCategory,
    ErrorRecord,
    Reconciliation,
    RegressionSummary,
    SkipKind,
    classify_error,
    normalize_error_category,
    parse_summary_line,
    reconcile,
)
from iso_assistant.verification.result import GateResult, TestCounts
from iso_assistant.verification.status import EvidenceStatus, RootCause

__all__ = [
    "AcceptanceDecision",
    "CapabilityCheck",
    "CapabilityKind",
    "CapabilityReport",
    "CapabilityRequirement",
    "CapabilityState",
    "CommandSpec",
    "DEFAULT_CATALOG",
    "ErrorCategory",
    "ErrorRecord",
    "EvidenceStatus",
    "GateCatalog",
    "GateDefinition",
    "GateResult",
    "Reconciliation",
    "RegressionSummary",
    "RootCause",
    "SkipKind",
    "TestCounts",
    "build_default_catalog",
    "check_capability",
    "classify",
    "classify_capability_only",
    "classify_error",
    "detect_all",
    "detect_gate_capability",
    "evaluate",
    "infer_root_cause",
    "normalize_error_category",
    "parse_summary_line",
    "reconcile",
]
```python
````

## Artifact: `TEST_APPENDIX_01.md`

````
# TASK 7.8.4-R2 - Test Appendix 01

Full text of every created or modified test file.

## T1 - `tests/unit/verification/test_regression.py`

- Repository-relative path: `tests/unit/verification/test_regression.py`
- Status: modified
- Git state: untracked
- Size: 14732 bytes
- SHA-256: `8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213`
- Purpose: Normalization, duplicate and invalid-category tests

```python
"""Tests for regression classification and reconciliation (TASK 7.8.4-R1)."""

from __future__ import annotations

import pytest

from iso_assistant.verification.regression import (
    ErrorCategory,
    RegressionSummary,
    SkipKind,
    classify_error,
    normalize_error_category,
    parse_summary_line,
    reconcile,
)
from iso_assistant.verification.result import TestCounts

COLLECTION_FILES = [
    "tests/unit/llm/test_ollama_adapter.py",
    "tests/unit/test_ai_provider_selection.py",
    "tests/unit/test_config.py",
    "tests/unit/test_e2e08_cleanup_helpers.py",
    "tests/unit/test_e2e08_runtime_context.py",
    "tests/unit/test_e2e08_smoke.py",
    "tests/unit/test_e2e_harness_integrity.py",
    "tests/unit/test_ollama_provider.py",
    "tests/unit/test_task_05_4_ai_integrity.py",
    "tests/unit/test_workflow_correlation.py",
    "tests/integration/test_assessment_reports_ui.py",
    "tests/integration/test_backup_restore_ui.py",
    "tests/integration/test_data_integrity_ui.py",
    "tests/integration/test_findings_review_ui.py",
    "tests/integration/test_risk_register_ui.py",
    "tests/integration/test_task_05_6a_streamlit_shell.py",
    "tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py",
    "tests/integration/test_task_05_6b_evidence_ui.py",
    "tests/integration/test_ui_rbac.py",
]

SETUP_NODES = [
    "tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey",
    "tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls",
    "tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario",
    "tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios",
]

MODULE_SKIPS = [
    "tests/integration/ui/test_compliance_workspace.py",
    "tests/integration/ui/test_create_project_ui.py",
    "tests/integration/ui/test_navigation_ui.py",
    "tests/integration/ui/test_project_switch_isolation_apptest.py",
]

IN_TEST_SKIPS = [f"tests/unit/test_skip_{index}.py::test_case" for index in range(18)]


def _historical_summary() -> RegressionSummary:
    errors = tuple(
        classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
        for node in COLLECTION_FILES
    ) + tuple(
        classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
        for node in SETUP_NODES
    )
    return RegressionSummary(
        counts=TestCounts(
            passed=1996, failed=8, skipped=22, errors=27, collected=2030
        ),
        errors=errors,
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )


def test_historical_fixture_reconciles() -> None:
    summary = _historical_summary()
    assert len(summary.errors) == 27
    assert len(summary.collection_errors) == 19
    assert len(summary.setup_errors) == 8
    assert len(summary.module_level_skips) == 4
    assert len(summary.in_test_skips) == 18

    result = reconcile(summary, collected=2030)
    assert result.ok
    assert result.diagnostics == ()
    assert result.collection_errors == 19
    assert result.setup_errors == 8
    assert result.module_level_skips == 4
    assert result.accounted == 2030
    assert result.difference == 4
    assert result.expected_difference == 4


def test_declared_errors_without_records_are_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any(
        "error_count_mismatch" in item and "declared=27" in item and "records=8" in item
        for item in result.diagnostics
    )


def test_declared_skips_without_records_are_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
            for node in COLLECTION_FILES
        )
        + tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS[:14]),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any(
        "skip_count_mismatch" in item
        and "declared=22" in item
        and "module=4" in item
        and "in_test=14" in item
        for item in result.diagnostics
    )


def test_collection_errors_represented_as_setup_errors_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.SETUP_ERROR)
            for node in COLLECTION_FILES + SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert result.collection_errors == 0
    assert result.setup_errors == 27
    assert any("collected_count_mismatch" in item for item in result.diagnostics)


def test_setup_errors_represented_as_collection_errors_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=tuple(
            classify_error(node, "cause", category=ErrorCategory.COLLECTION_ERROR)
            for node in COLLECTION_FILES + SETUP_NODES
        ),
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary)
    assert not result.ok
    assert result.collection_errors == 27
    assert result.setup_errors == 0
    assert any("collected_count_mismatch" in item for item in result.diagnostics)


def test_incorrect_collected_argument_rejected() -> None:
    result = reconcile(_historical_summary(), collected=2031)
    assert not result.ok
    assert any(
        "collected_argument_mismatch" in item and "argument=2031" in item
        for item in result.diagnostics
    )


def test_duplicate_error_ids_rejected() -> None:
    summary = _historical_summary()
    duplicate = summary.errors[0]
    summary = RegressionSummary(
        counts=summary.counts,
        errors=summary.errors + (duplicate,),
        module_level_skips=summary.module_level_skips,
        in_test_skips=summary.in_test_skips,
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_error_id" in item for item in result.diagnostics)


def test_duplicate_skip_ids_rejected() -> None:
    summary = _historical_summary()
    summary = RegressionSummary(
        counts=summary.counts,
        errors=summary.errors,
        module_level_skips=summary.module_level_skips,
        in_test_skips=summary.in_test_skips + (summary.in_test_skips[0],),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_skip_id" in item for item in result.diagnostics)


def test_missing_category_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category=None),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_contradictory_category_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category="BOGUS"),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_negative_counts_rejected() -> None:
    with pytest.raises(ValueError):
        TestCounts(passed=-1)


def test_zero_error_and_zero_skip_scenario() -> None:
    summary = RegressionSummary(counts=TestCounts(collected=0))
    result = reconcile(summary)
    assert result.ok
    assert result.diagnostics == ()


def test_zero_declared_errors_with_records_rejected() -> None:
    summary = RegressionSummary(
        counts=TestCounts(collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause"),),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("unexpected_error_records" in item for item in result.diagnostics)


def test_skip_kind_values_are_distinct() -> None:
    assert SkipKind.MODULE_LEVEL.value == "MODULE_LEVEL"
    assert SkipKind.IN_TEST.value == "IN_TEST"


def test_parse_summary_line() -> None:
    counts = parse_summary_line(
        "8 failed, 1996 passed, 22 skipped, 1 warning, 27 errors in 582.79s"
    )
    assert counts is not None
    assert counts.failed == 8
    assert counts.passed == 1996
    assert counts.skipped == 22
    assert counts.errors == 27


def test_parse_summary_line_returns_none_without_counts() -> None:
    assert parse_summary_line("no tests ran in 0.01s") is None


def test_string_collection_category_classifies_like_enum() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category="COLLECTION_ERROR"),),
    )
    assert len(summary.collection_errors) == 1
    assert len(summary.setup_errors) == 0
    assert summary.uncategorized_errors == ()
    result = reconcile(summary)
    assert result.ok
    assert result.collection_errors == 1


def test_string_setup_category_classifies_like_enum() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=1, failed=0, skipped=0, errors=1, collected=2),
        errors=(classify_error("tests/unit/test_x.py::test_a", "cause", category="SETUP_ERROR"),),
    )
    assert len(summary.setup_errors) == 1
    assert len(summary.collection_errors) == 0
    result = reconcile(summary)
    assert result.ok
    assert result.setup_errors == 1


def test_normalize_error_category_accepts_enum_and_exact_strings() -> None:
    assert normalize_error_category(ErrorCategory.COLLECTION_ERROR) is ErrorCategory.COLLECTION_ERROR
    assert normalize_error_category("COLLECTION_ERROR") is ErrorCategory.COLLECTION_ERROR
    assert normalize_error_category("SETUP_ERROR") is ErrorCategory.SETUP_ERROR


def test_normalize_error_category_rejects_unknown_and_unsupported() -> None:
    assert normalize_error_category(None) is None
    assert normalize_error_category("BOGUS") is None
    assert normalize_error_category(123) is None
    assert normalize_error_category(["COLLECTION_ERROR"]) is None


def test_two_distinct_records_with_same_node_id_are_duplicates() -> None:
    first = classify_error("tests/unit/test_x.py", "first", category=ErrorCategory.COLLECTION_ERROR)
    second = classify_error("tests/unit/test_x.py", "second", category=ErrorCategory.SETUP_ERROR)
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=2, collected=1),
        errors=(first, second),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_error_id" in item for item in result.diagnostics)


def test_same_skip_id_across_module_and_in_test_is_duplicate() -> None:
    shared = "tests/integration/ui/test_shared.py"
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=2, errors=0, collected=0),
        module_level_skips=(shared,),
        in_test_skips=(shared,),
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("duplicate_skip_id" in item for item in result.diagnostics)


def test_unknown_category_is_reported_and_not_reclassified() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category="BOGUS"),),
    )
    assert summary.collection_errors == ()
    assert summary.setup_errors == ()
    assert len(summary.uncategorized_errors) == 1
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)
    assert any("category_count_mismatch" in item for item in result.diagnostics)


def test_missing_category_is_reported_and_not_reclassified() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category=None),),
    )
    assert summary.uncategorized_errors != ()
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_unsupported_category_type_is_reported() -> None:
    summary = RegressionSummary(
        counts=TestCounts(passed=0, failed=0, skipped=0, errors=1, collected=0),
        errors=(classify_error("tests/unit/test_x.py", "cause", category=123),),  # type: ignore[arg-type]
    )
    result = reconcile(summary)
    assert not result.ok
    assert any("invalid_category" in item for item in result.diagnostics)


def test_historical_fixture_still_reconciles_with_string_categories() -> None:
    errors = tuple(
        classify_error(node, "cause", category="COLLECTION_ERROR") for node in COLLECTION_FILES
    ) + tuple(
        classify_error(node, "cause", category="SETUP_ERROR") for node in SETUP_NODES
    )
    summary = RegressionSummary(
        counts=TestCounts(passed=1996, failed=8, skipped=22, errors=27, collected=2030),
        errors=errors,
        module_level_skips=tuple(MODULE_SKIPS),
        in_test_skips=tuple(IN_TEST_SKIPS),
    )
    result = reconcile(summary, collected=2030)
    assert result.ok
    assert result.collection_errors == 19
    assert result.setup_errors == 8
    assert result.accounted == 2030
```python

## T2 - `tests/unit/verification/test_result.py`

- Repository-relative path: `tests/unit/verification/test_result.py`
- Status: modified
- Git state: untracked
- Size: 8076 bytes
- SHA-256: `AF8A6031E30EB8B361C8510D77EECF31B1472EF542886DACF7DAF555C628F29E`
- Purpose: Whole-payload and workdir redaction tests

```python
"""Tests for the gate result contract (TASK 7.8.4)."""

from __future__ import annotations

import json

import pytest

from iso_assistant.verification.capabilities import CapabilityCheck, CapabilityReport, CapabilityState
from iso_assistant.verification.catalog import CapabilityKind, CapabilityRequirement
from iso_assistant.verification.commands import CommandSpec
from iso_assistant.verification.result import (
    OUTCOME_EXECUTED,
    OUTCOME_NOT_EXECUTED,
    GateResult,
    TestCounts,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause


def _result(**overrides: object) -> GateResult:
    base = dict(
        gate_id="G1",
        status=EvidenceStatus.VERIFIED,
        technical_outcome=OUTCOME_EXECUTED,
        root_cause=RootCause.NONE,
        explanation="all unit tests passed",
        exit_code=0,
        evidence_refs=("appendices/C1.txt",),
    )
    base.update(overrides)
    return GateResult(**base)  # type: ignore[arg-type]


def test_valid_result_construction() -> None:
    result = _result()
    assert result.status is EvidenceStatus.VERIFIED
    assert result.executed


def test_invalid_status_rejected() -> None:
    with pytest.raises(ValueError):
        _result(status="PASS")


def test_missing_evidence_does_not_become_verified() -> None:
    with pytest.raises(ValueError):
        _result(evidence_refs=())


def test_zero_exit_without_evidence_does_not_become_verified() -> None:
    with pytest.raises(ValueError):
        _result(evidence_refs=(), technical_outcome=OUTCOME_NOT_EXECUTED)


def test_nonzero_exit_cannot_be_verified() -> None:
    with pytest.raises(ValueError):
        _result(exit_code=1)


def test_blocked_requires_root_cause() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NONE,
            exit_code=None,
            evidence_refs=(),
        )


def test_serialization_is_deterministic() -> None:
    first = _result(counts=TestCounts(passed=3, collected=3)).to_dict()
    second = _result(counts=TestCounts(passed=3, collected=3)).to_dict()
    assert first == second
    assert list(first) == list(second)


def test_sensitive_values_are_redacted() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest", "--token", "sk-secret")),
        explanation="failed with sk-secret",
        secrets=("sk-secret",),
    )
    payload = result.to_dict()
    assert "sk-secret" not in payload["command"]
    assert "sk-secret" not in payload["explanation"]
    assert "***REDACTED***" in payload["command"]


def test_verified_with_limitations_requires_execution() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            exit_code=None,
            limitations=("partial coverage",),
        )


def test_verified_with_limitations_requires_zero_exit() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
            exit_code=1,
            limitations=("partial coverage",),
        )


def test_verified_with_limitations_requires_concrete_limitation() -> None:
    with pytest.raises(ValueError):
        _result(status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS, limitations=())


def test_verified_with_limitations_valid() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("browser E2E not executed",),
    )
    assert result.status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_not_applicable_cannot_be_executed() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.NOT_APPLICABLE,
            root_cause=RootCause.OUT_OF_SCOPE,
            evidence_refs=(),
        )


def test_not_applicable_requires_out_of_scope_root_cause() -> None:
    with pytest.raises(ValueError):
        _result(
            status=EvidenceStatus.NOT_APPLICABLE,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NONE,
            exit_code=None,
            evidence_refs=(),
        )


def test_serialized_sensitive_fields_are_redacted() -> None:
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        limitations=("token sk-secret leaked",),
        evidence_refs=("appendices/sk-secret.txt",),
        workdir="C:\\users\\sk-secret",
        secrets=("sk-secret",),
    )
    payload = result.to_dict()
    assert "sk-secret" not in payload["workdir"]
    assert all("sk-secret" not in ref for ref in payload["evidence_refs"])
    assert all("sk-secret" not in item for item in payload["limitations"])

def test_counts_reject_negative_values() -> None:
    with pytest.raises(ValueError):
        TestCounts(passed=-1)


def _capability(detail: str) -> CapabilityReport:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "synthetic-tool")
    return CapabilityReport(
        gate_id="G1",
        checks=(CapabilityCheck(requirement, CapabilityState.EXECUTABLE_MISSING, detail),),
    )


def test_secret_in_every_field_is_absent_from_whole_payload() -> None:
    secret = "sk-synthetic-0001"
    result = _result(
        status=EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        command=CommandSpec(("python", "-m", "pytest", secret), workdir=f"C:\\tmp\\{secret}"),
        workdir=f"C:\\tmp\\{secret}",
        explanation=f"failed with {secret}",
        evidence_refs=(f"appendices/{secret}.txt",),
        limitations=(f"token {secret} leaked",),
        capability=_capability(f"missing {secret}"),
        secrets=(secret,),
    )
    payload = result.to_dict()
    serialized = json.dumps(payload, sort_keys=True)
    assert secret not in serialized
    assert "***REDACTED***" in serialized


def test_secret_only_in_workdir_is_redacted_in_command_and_workdir() -> None:
    secret = "sk-synthetic-0002"
    result = _result(
        command=CommandSpec(("python", "-m", "pytest"), workdir=f"C:\\tmp\\{secret}"),
        workdir=f"C:\\tmp\\{secret}",
        secrets=(secret,),
    )
    payload = result.to_dict()
    assert secret not in payload["command"]
    assert secret not in payload["workdir"]
    assert "***REDACTED***" in payload["command"]
    assert "***REDACTED***" in payload["workdir"]


def test_command_spec_redact_covers_workdir_without_mutating_original() -> None:
    secret = "sk-synthetic-0003"
    original = CommandSpec(("python", secret), workdir=f"C:\\tmp\\{secret}")
    redacted = original.redact((secret,))
    assert original.argv == ("python", secret)
    assert original.workdir == f"C:\\tmp\\{secret}"
    assert secret not in redacted.render()
    assert "***REDACTED***" in redacted.render()


def test_multiple_secrets_are_all_redacted() -> None:
    first = "sk-synthetic-0004"
    second = "sk-synthetic-0005"
    result = _result(
        command=CommandSpec(("python", first, second), workdir=f"C:\\{first}\\{second}"),
        explanation=f"{first} and {second}",
        secrets=(first, second),
    )
    serialized = json.dumps(result.to_dict(), sort_keys=True)
    assert first not in serialized
    assert second not in serialized


def test_empty_secret_list_leaves_payload_unchanged() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest"), workdir="C:\\tmp"),
        explanation="plain text",
        secrets=(),
    )
    payload = result.to_dict()
    assert payload["command"] == "python -m pytest (workdir=C:\\tmp)"
    assert payload["explanation"] == "plain text"


def test_strings_without_secrets_are_not_redacted() -> None:
    result = _result(
        command=CommandSpec(("python", "-m", "pytest")),
        explanation="all good",
        secrets=("sk-synthetic-0006",),
    )
    payload = result.to_dict()
    assert payload["command"] == "python -m pytest"
    assert payload["explanation"] == "all good"
```python

## T3 - `tests/unit/verification/test_capabilities.py`

- Repository-relative path: `tests/unit/verification/test_capabilities.py`
- Status: modified
- Git state: untracked
- Size: 8610 bytes
- SHA-256: `3CB08F789B3BFD207B119A5FC4005B1011758A9F819DED801EE793BFE87D2D2C`
- Purpose: Declaration states, path containment, symlink and access-error tests

```python
"""Tests for read-only capability detection (TASK 7.8.4-R2)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from iso_assistant.verification.capabilities import (
    CapabilityState,
    check_capability,
    detect_all,
)
from iso_assistant.verification.catalog import (
    CapabilityKind,
    CapabilityRequirement,
    DEFAULT_CATALOG,
)

ROOT = Path(__file__).resolve().parents[3]


def _package(name: str, declared_in: str | None = None) -> CapabilityRequirement:
    return CapabilityRequirement(CapabilityKind.PYTHON_PACKAGE, name, declared_in=declared_in)


def _artifact(name: str) -> CapabilityRequirement:
    return CapabilityRequirement(CapabilityKind.REPOSITORY_ARTIFACT, name)


def test_installed_dependency() -> None:
    check = check_capability(_package("pytest"))
    assert check.state is CapabilityState.INSTALLED
    assert check.satisfied


def test_missing_declared_dependency_is_verified_against_declaration_source() -> None:
    check = check_capability(
        _package("httpx", declared_in="pyproject.toml"), project_root=ROOT
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True
    assert check.blocking


def test_declaration_is_not_proof_without_project_root() -> None:
    check = check_capability(_package("httpx", declared_in="pyproject.toml"))
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None


def test_declaration_source_without_mention_is_package_not_declared() -> None:
    check = check_capability(
        _package("definitely-not-declared", declared_in="pyproject.toml"),
        project_root=ROOT,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_declared_package_absent_from_environment(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndependencies = ['synthetic-declared-only']\n",
        encoding="utf-8",
    )
    check = check_capability(
        _package("synthetic-declared-only", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_package_absent_from_checked_declaration(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndependencies = ['other-package']\n",
        encoding="utf-8",
    )
    check = check_capability(
        _package("synthetic-absent", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_declaration_file_missing_is_unknown(tmp_path: Path) -> None:
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "missing" in check.detail


def test_declaration_file_unreadable_is_unknown(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\ndependencies = []\n", encoding="utf-8")

    def _raise(*args: object, **kwargs: object) -> str:
        raise OSError("denied")

    monkeypatch.setattr(Path, "read_text", _raise)
    check = check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "unreadable" in check.detail


def test_declaration_substring_fallback_is_not_exact(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").write_text(
        "synthetic-package-extra==1.0\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-package", declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED
    assert check.declaration_verified is False


def test_missing_executable() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "definitely-not-real-exe")
    check = check_capability(requirement)
    assert check.state is CapabilityState.EXECUTABLE_MISSING


def test_missing_repository_artifact_with_root() -> None:
    check = check_capability(
        _artifact("docs/reports/does-not-exist-7-8-4-r2"), project_root=ROOT
    )
    assert check.state is CapabilityState.ARTIFACT_ABSENT


def test_repository_artifact_without_root_is_unknown() -> None:
    check = check_capability(_artifact("docs/reports/anything"))
    assert check.state is CapabilityState.UNKNOWN
    assert "project root" in check.detail


def test_absolute_path_inside_root(tmp_path: Path) -> None:
    (tmp_path / "inside.txt").write_text("x", encoding="utf-8")
    check = check_capability(_artifact(str(tmp_path / "inside.txt")), project_root=tmp_path)
    assert check.state is CapabilityState.ARTIFACT_PRESENT


def test_absolute_path_outside_root_is_rejected(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-7-8-4-r2.txt"
    check = check_capability(_artifact(str(outside)), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_relative_path_inside_root(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "file.txt").write_text("x", encoding="utf-8")
    check = check_capability(_artifact("docs/file.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.ARTIFACT_PRESENT


def test_parent_traversal_outside_root_is_rejected(tmp_path: Path) -> None:
    check = check_capability(_artifact("../outside.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_multi_level_parent_traversal_is_rejected(tmp_path: Path) -> None:
    check = check_capability(_artifact("../../outside.txt"), project_root=tmp_path)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_symlink_escape_is_rejected_when_supported(tmp_path: Path) -> None:
    outside_dir = tmp_path.parent / "outside-dir-7-8-4-r2"
    outside_dir.mkdir(exist_ok=True)
    (outside_dir / "secret.txt").write_text("x", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported on this platform")
    check = check_capability(_artifact("link/secret.txt"), project_root=root)
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_filesystem_access_error_is_unknown(tmp_path: Path) -> None:
    def _denied(value: str) -> bool:
        raise OSError("denied")

    check = check_capability(_artifact("anything.txt"), project_root=tmp_path, exists=_denied)
    assert check.state is CapabilityState.UNKNOWN
    assert "could not be inspected" in check.detail


def test_unknown_capability_kind() -> None:
    requirement = CapabilityRequirement("UNKNOWN_KIND", "mystery")  # type: ignore[arg-type]
    check = check_capability(requirement)
    assert check.state is CapabilityState.UNKNOWN


def test_detection_does_not_modify_environment() -> None:
    env_before = dict(os.environ)
    path_before = list(sys.path)
    detect_all(DEFAULT_CATALOG, project_root=ROOT)
    assert dict(os.environ) == env_before
    assert list(sys.path) == path_before


def test_same_root_is_stable_across_working_directories(tmp_path, monkeypatch) -> None:
    first = check_capability(_artifact("docs/reports/anything"), project_root=ROOT)
    monkeypatch.chdir(tmp_path)
    second = check_capability(_artifact("docs/reports/anything"), project_root=ROOT)
    assert first.state is second.state is CapabilityState.ARTIFACT_ABSENT


def test_declaration_is_not_installation() -> None:
    declared = check_capability(_package("httpx", declared_in="pyproject.toml"))
    installed = check_capability(_package("httpx"))
    assert declared.state is not CapabilityState.INSTALLED
    assert installed.state is CapabilityState.PACKAGE_NOT_DECLARED
```python

## T4 - `tests/unit/verification/test_evaluator.py`

- Repository-relative path: `tests/unit/verification/test_evaluator.py`
- Status: modified
- Git state: untracked
- Size: 9108 bytes
- SHA-256: `EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520`
- Purpose: Optional status matrix, missing optional, negative input, deterministic order

```python
"""Tests for milestone acceptance evaluation (TASK 7.8.4-R2)."""

from __future__ import annotations

import dataclasses

import pytest

from iso_assistant.verification.catalog import DEFAULT_CATALOG, GateCatalog
from iso_assistant.verification.evaluator import evaluate
from iso_assistant.verification.result import (
    OUTCOME_EXECUTED,
    OUTCOME_NOT_EXECUTED,
    GateResult,
)
from iso_assistant.verification.status import EvidenceStatus, RootCause

VERIFIED = dict(
    technical_outcome=OUTCOME_EXECUTED,
    root_cause=RootCause.NONE,
    explanation="ok",
    exit_code=0,
    evidence_refs=("appendices/C1.txt",),
)


def _result(gate_id: str, status: EvidenceStatus) -> GateResult:
    if status is EvidenceStatus.VERIFIED:
        return GateResult(gate_id=gate_id, status=status, **VERIFIED)  # type: ignore[arg-type]
    if status is EvidenceStatus.VERIFIED_WITH_LIMITATIONS:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_EXECUTED,
            root_cause=RootCause.ACCEPTED_LIMITATION,
            explanation="ok with limitations",
            exit_code=0,
            evidence_refs=("appendices/C1.txt",),
            limitations=("browser E2E not executed",),
        )
    if status is EvidenceStatus.BLOCKED_BY_ENVIRONMENT:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.MISSING_EXECUTABLE,
            explanation="tool missing",
            exit_code=None,
            evidence_refs=(),
        )
    if status is EvidenceStatus.NOT_VERIFIED:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_EXECUTED,
            root_cause=RootCause.TEST_FAILURE,
            explanation="assertion failed",
            exit_code=1,
            evidence_refs=("appendices/C1.txt",),
        )
    if status is EvidenceStatus.PARTIAL:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_EXECUTED,
            root_cause=RootCause.PARTIAL_GATE_COVERAGE,
            explanation="partial coverage",
            exit_code=1,
            evidence_refs=("appendices/C1.txt",),
        )
    if status is EvidenceStatus.NOT_AVAILABLE:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.NO_EXECUTION_EVIDENCE,
            explanation="no evidence available",
            exit_code=None,
            evidence_refs=(),
        )
    if status is EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_EXECUTED,
            root_cause=RootCause.NO_EXECUTION_EVIDENCE,
            explanation="executed without recorded evidence",
            exit_code=0,
            evidence_refs=(),
        )
    if status is EvidenceStatus.NOT_APPLICABLE:
        return GateResult(
            gate_id=gate_id,
            status=status,
            technical_outcome=OUTCOME_NOT_EXECUTED,
            root_cause=RootCause.OUT_OF_SCOPE,
            explanation="out of scope",
            exit_code=None,
            evidence_refs=(),
        )
    raise AssertionError(f"unhandled status {status}")


def _all_verified() -> list[GateResult]:
    return [_result(gate.gate_id, EvidenceStatus.VERIFIED) for gate in DEFAULT_CATALOG]


def _replace(results: list[GateResult], gate_id: str, status: EvidenceStatus) -> list[GateResult]:
    return [
        _result(gate_id, status) if result.gate_id == gate_id else result for result in results
    ]


def _optional_catalog(gate_id: str = "G9") -> GateCatalog:
    return dataclasses.replace(
        DEFAULT_CATALOG,
        gates=tuple(
            dataclasses.replace(gate, mandatory=False) if gate.gate_id == gate_id else gate
            for gate in DEFAULT_CATALOG
        ),
    )


def test_all_mandatory_verified() -> None:
    decision = evaluate(_all_verified())
    assert decision.overall is EvidenceStatus.VERIFIED
    assert decision.verified == DEFAULT_CATALOG.ids()


def test_mandatory_gate_blocked() -> None:
    decision = evaluate(_replace(_all_verified(), "G6", EvidenceStatus.BLOCKED_BY_ENVIRONMENT))
    assert decision.overall is EvidenceStatus.BLOCKED_BY_ENVIRONMENT
    assert "G6" in decision.blocked


def test_mandatory_gate_not_verified() -> None:
    decision = evaluate(_replace(_all_verified(), "G1", EvidenceStatus.NOT_VERIFIED))
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G1" in decision.unverified


def test_mandatory_not_applicable_is_not_verified() -> None:
    decision = evaluate(_replace(_all_verified(), "G1", EvidenceStatus.NOT_APPLICABLE))
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G1" in decision.not_applicable


def test_optional_gate_explicit_not_applicable() -> None:
    catalog = _optional_catalog()
    results = [
        _result(gate.gate_id, EvidenceStatus.VERIFIED)
        for gate in catalog
        if gate.gate_id != "G9"
    ]
    results.append(_result("G9", EvidenceStatus.NOT_APPLICABLE))
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED
    assert "G9" in decision.not_applicable
    assert decision.missing_optional == ()


def test_optional_gate_missing_is_not_not_applicable() -> None:
    catalog = _optional_catalog()
    results = [
        _result(gate.gate_id, EvidenceStatus.VERIFIED)
        for gate in catalog
        if gate.gate_id != "G9"
    ]
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED_WITH_LIMITATIONS
    assert decision.missing_optional == ("G9",)
    assert decision.not_applicable == ()
    assert any("G9" in reason and "no result" in reason for reason in decision.reasons)


def test_mandatory_missing_result_is_not_verified() -> None:
    decision = evaluate(_all_verified()[:-1])
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert "G9" in decision.unverified


def test_optional_gate_blocked_is_limitations() -> None:
    catalog = _optional_catalog()
    results = [
        _result(gate.gate_id, EvidenceStatus.VERIFIED)
        for gate in catalog
        if gate.gate_id != "G9"
    ]
    results.append(_result("G9", EvidenceStatus.BLOCKED_BY_ENVIRONMENT))
    decision = evaluate(results, catalog)
    assert decision.overall is EvidenceStatus.VERIFIED_WITH_LIMITATIONS
    assert "G9" in decision.blocked


@pytest.mark.parametrize(
    "status",
    [
        EvidenceStatus.VERIFIED,
        EvidenceStatus.VERIFIED_WITH_LIMITATIONS,
        EvidenceStatus.BLOCKED_BY_ENVIRONMENT,
        EvidenceStatus.NOT_VERIFIED,
        EvidenceStatus.PARTIAL,
        EvidenceStatus.NOT_AVAILABLE,
        EvidenceStatus.IMPLEMENTED_NOT_FULLY_VERIFIED,
        EvidenceStatus.NOT_APPLICABLE,
    ],
)
def test_optional_gate_status_policy(status: EvidenceStatus) -> None:
    catalog = _optional_catalog()
    results = [
        _result(gate.gate_id, EvidenceStatus.VERIFIED)
        for gate in catalog
        if gate.gate_id != "G9"
    ]
    results.append(_result("G9", status))
    decision = evaluate(results, catalog)
    payload = decision.to_dict()
    assert "G9" in payload["verified"] + payload["verified_with_limitations"] + payload[
        "blocked"
    ] + payload["unverified"] + payload["partial"] + payload["not_applicable"]
    assert any("G9" in reason for reason in decision.reasons)
    if status is EvidenceStatus.VERIFIED:
        assert decision.overall is EvidenceStatus.VERIFIED
    elif status is EvidenceStatus.NOT_APPLICABLE:
        assert decision.overall is EvidenceStatus.VERIFIED
        assert "G9" in decision.not_applicable
    else:
        assert decision.overall is EvidenceStatus.VERIFIED_WITH_LIMITATIONS


def test_unknown_gate_id_rejected() -> None:
    results = _all_verified()
    results.append(_result("G10", EvidenceStatus.VERIFIED))
    with pytest.raises(ValueError, match="Unknown gate id"):
        evaluate(results)


def test_duplicate_gate_id_rejected() -> None:
    results = _all_verified()
    results.append(_result("G1", EvidenceStatus.VERIFIED))
    with pytest.raises(ValueError, match="Duplicate gate result"):
        evaluate(results)


def test_critical_failure_cannot_be_hidden() -> None:
    decision = evaluate(_replace(_all_verified(), "G1", EvidenceStatus.NOT_VERIFIED))
    assert decision.overall is EvidenceStatus.NOT_VERIFIED
    assert decision.verified == tuple(f"G{index}" for index in range(2, 10))


def test_decision_is_deterministic() -> None:
    first = evaluate(_all_verified()).to_dict()
    second = evaluate(_all_verified()).to_dict()
    assert first == second
    assert list(first) == list(second)


def test_gate_order_is_catalog_order() -> None:
    decision = evaluate(_all_verified())
    assert decision.verified == DEFAULT_CATALOG.ids()
```python
````

## Artifact: `SHA256_MANIFEST.txt`

````
BF8F10F260257624A702335C3E0A313A406A475C5CD5A1B6000DB00CC78AC6D0  TASK_7_8_4_R2_COMPLETION_REPORT.md
B2FD5B4C805AEE7B0CB2F764C98128BC5A16F0E9119A2E418D44444A6929595F  TASK_7_8_4_R2_FINDINGS_REGISTER.md
C213B850FC75FCF24A4AA409A44AA4ABB17D431E67F3EB7646D5DE54DDEE6E31  TASK_7_8_4_R2_TEST_EVIDENCE.md
F49804DF5A57181246FA11F74F7A0485FBC5AB7E7E4AE74AF8A8C1C87239BB8D  TASK_7_8_4_R2_GIT_STATE.md
6D7C440D02B9E359209947511E9E9ECC472401A7011C824195BDB11F158F5A0E  TASK_7_8_4_R2_SOURCE_INVENTORY.md
D16C7A31EF245203E58A1FAF45A94E402CDEDB7B2595A606A25F3AC17809B830  TASK_7_8_4_R2_ARCHITECTURE_DELTA.md
44BC1DA4B0174B36B1B2E12C3FC3597035CAC815C4F20BAC57872D4D85594E3A  SOURCE_APPENDIX_01.md
ADBF208835B0510C4DD9588D4DED43F919171729C8BF2B2528B837865135B05E  TEST_APPENDIX_01.md
````
