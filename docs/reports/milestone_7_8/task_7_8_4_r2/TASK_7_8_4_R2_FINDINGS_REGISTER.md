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