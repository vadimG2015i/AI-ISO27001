# TASK 7.8.4-R4 - Findings Register

Statuses use the approved vocabulary only. Historical IDs are preserved; no finding was renamed or merged.

## 1. Consolidated findings

| ID | Severity | Description and impact | Affected files / locations | Remediation | Evidence | Status | Residual risk | Independent acceptance |
|----|----------|------------------------|----------------------------|-------------|----------|--------|---------------|------------------------|
| F-AUD-1 | High | Project uniqueness could be bypassed by case/whitespace variants | `db/models.py`, `services/project_service.py` | TASK 7.8.1 | `tests/unit/services/test_project_service.py`, `tests/integration/services/test_project_integrity.py` | VERIFIED | None known | Required |
| F-AUD-2 | High | Migration 14 index/constraint mismatch | `db/migrations.py` | TASK 7.8.1 | migration tests | VERIFIED | None known | Required |
| F-AUD-3 | Medium | Duplicate integrity error not distinguished | `services/project_service.py` | TASK 7.8.1 | service tests | VERIFIED | None known | Required |
| F-AUD-4 | Medium | Self-approval of risk acceptance | `services/*` | TASK 7.8.1 | risk tests | VERIFIED | None known | Required |
| F-AUD-5 | Medium | Audit log lost previous state | `AuditLogger.log_action` | TASK 7.8.1 | audit tests | VERIFIED | None known | Required |
| F-AUD-6 | Low | Evidence taxonomy incomplete | Milestone 7.7 evidence | Accepted in 7.7.6 | `MASTER_ACCEPTANCE_MATRIX.md` | VERIFIED WITH LIMITATIONS | Taxonomy accepted, not extended | Required |
| F-AUD-7 | Medium | Project archive provenance | `src.zip` | TASK 7.8.1 | R1 appendices | VERIFIED WITH LIMITATIONS | Archive incomplete | Required |
| F-782-01 | High | UI runtime error handling | `ui/runtime.py` | TASK 7.8.2 / R1 | `tests/unit/ui/test_runtime.py` | VERIFIED | Browser runtime not executed | Required |
| F-782-02 | High | Project/document context isolation | `ui/context.py` | TASK 7.8.2 / R1 | `test_context.py`, `test_context_isolation.py` | VERIFIED | AppTest not executed | Required |
| F-782-03 | Medium | Navigation targets | `ui/navigation.py` | TASK 7.8.2 / R1 | `test_navigation_targets.py` | VERIFIED | None known | Required |
| F-782-04 | Medium | Trusted session resolution | `ui/auth.py` | TASK 7.8.2 / R1 | `test_context.py` | VERIFIED | None known | Required |
| F-782-05 | Low | Widget key collisions | `ui/context.py` | TASK 7.8.2 / R1 | `test_context.py` | VERIFIED | None known | Required |
| F-782-06 | Medium | Project switch cleanup | `ui/auth.py` | TASK 7.8.2 / R1 | `test_context_isolation.py` | VERIFIED | AppTest skipped | Required |
| F-784-01 | High | `ErrorCategory` strings not classified | `verification/regression.py` | R2 | `test_regression.py::test_string_collection_category_classifies_like_enum`, `test_string_setup_category_classifies_like_enum` | VERIFIED | None known | Required |
| F-784-02 | High | `CommandSpec.workdir` not redacted | `verification/commands.py` | R2 | `test_result.py::test_secret_only_in_workdir_is_redacted_in_command_and_workdir` | VERIFIED | Caller-supplied secrets only | Required |
| F-784-03 | High | Declaration state conflated | `verification/capabilities.py` | R2 | `test_capabilities.py::test_declaration_source_without_mention_is_package_not_declared` | VERIFIED | None known | Required |
| F-784-04 | High | Artifact path escape | `verification/capabilities.py` | R2 | `test_capabilities.py::test_absolute_path_outside_root_is_rejected`, `test_parent_traversal_outside_root_is_rejected` | VERIFIED | Symlink test platform-dependent | Required |
| F-784-05 | High | Missing optional became NOT_APPLICABLE | `verification/evaluator.py` | R2 | `test_evaluator.py::test_optional_gate_missing_is_not_not_applicable` | VERIFIED | None known | Required |
| F-784-06 | Medium | Substring declaration matching | `verification/capabilities.py` | R2 (limitation), R4 (PEP 508) | `test_capabilities.py::test_pep508_*`, `test_pep508_malformed_is_unknown` | VERIFIED WITH LIMITATIONS | Non-TOML/requirements formats still substring | Required |
| F-784-07 | Medium | Optional status coverage | `verification/evaluator.py` | R2 | `test_evaluator.py::test_optional_gate_status_policy` | VERIFIED | None known | Required |
| F-784-08 | Medium | Cross-component contract drift | `verification/*` | R2 | targeted suite | VERIFIED | None known | Required |
| F-784-09 | High | Capability name not redacted | `verification/result.py` | R3 | `test_result.py::test_secret_in_capability_requirement_name_is_redacted` | VERIFIED | Caller-supplied secrets only | Required |
| AUDIT-05 | Medium | Missing error records read as zero | `verification/regression.py` | R2 | `test_regression.py::test_declared_errors_without_records_are_rejected` | VERIFIED | None known | Required |
| AUDIT-12 | High | Evaluator hid negative mandatory result | `verification/evaluator.py` | R2 | `test_evaluator.py::test_critical_failure_cannot_be_hidden` | VERIFIED | None known | Required |
| AUDIT-16 | High | Mandatory NOT_APPLICABLE treated as satisfying | `verification/evaluator.py` | R2 | `test_evaluator.py::test_mandatory_not_applicable_is_not_verified` | VERIFIED | None known | Required |
| AUDIT-17 | Medium | Duplicate gate ids accepted | `verification/evaluator.py` | R2 | `test_evaluator.py::test_duplicate_gate_id_rejected` | VERIFIED | None known | Required |
| AUDIT-18 | Medium | Unknown gate ids accepted | `verification/evaluator.py` | R2 | `test_evaluator.py::test_unknown_gate_id_rejected` | VERIFIED | None known | Required |
| AUDIT-19 | High | Missing result conflated with NOT_APPLICABLE | `verification/evaluator.py` | R2 | `test_evaluator.py::test_optional_gate_missing_is_not_not_applicable` | VERIFIED | None known | Required |
| R3-01 | High | Declaration path not confined | `verification/capabilities.py` | R3 | `test_capabilities.py::test_declaration_parent_traversal_is_rejected` | VERIFIED | None known | Required |
| R3-02 | High | Malformed TOML raised or read as absence | `verification/capabilities.py` | R3 | `test_capabilities.py::test_toml_*_wrong_type_is_unknown` | VERIFIED | None known | Required |
| R3-03 | High | Capability name not redacted | `verification/result.py` | R3 | `test_result.py::test_secret_in_capability_requirement_name_is_redacted` | VERIFIED | Caller-supplied secrets only | Required |
| R3-04 | Low | R2 line counts wrong | R2 reports | R3 | `TASK_7_8_4_R3_SOURCE_INVENTORY.md` | VERIFIED | Historical report not rewritten | Required |
| R3-05 | Medium | R1/R2 regression risk | `verification/*` | R3 | targeted suite | VERIFIED | Full gates env-blocked | Required |
| R4-01 | High | PEP 735 `include-group` treated as invalid | `verification/capabilities.py` | R4 | `test_capabilities.py::test_dependency_group_nested_include_group`, `test_dependency_group_cycle_is_unknown` | VERIFIED | None known | Required |
| R4-02 | High | Simplified requirement regex false positives | `verification/capabilities.py` | R4 | `test_capabilities.py::test_pep508_malformed_is_unknown`, `test_pep508_option_is_not_a_package_name` | VERIFIED | Fallback parser if `packaging` absent | Required |
| R4-03 | Low | Historical line-count discrepancy | R2/R3 reports | R4 | `TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md` | VERIFIED | Original logs preserved | Required |
| ENV-01 | High | Ruff unavailable | environment | Not remediable in R4 | `F3_ruff.log` | BLOCKED BY ENVIRONMENT | Lint gate unverified | Required |
| ENV-02 | High | UI AppTest / browser E2E unavailable | environment | Not remediable in R4 | `F2_integration.log`, `F2_full.log` | BLOCKED BY ENVIRONMENT | UI/browser gates unverified | Required |
| ENV-03 | Medium | No verified baseline | environment | Not remediable in R4 | Git history | NOT VERIFIED | Pre-existing status unproven | Required |
| R4-04 | High | Full regression and lint gates blocked | environment | Not remediable in R4 | `F2_full.log`, `F3_ruff.log` | BLOCKED BY ENVIRONMENT | Missing `httpx`, `streamlit`, `ruff`, artifacts | Required |
| R4-05 | Medium | No baseline for failure attribution | environment | Not remediable in R4 | this register | NOT VERIFIED | Pre-existing status unproven | Required |

### Historical ENV mapping

| Historical ID | R4 reference | Meaning |
|---------------|--------------|---------|
| ENV-01 | R4-04 (lint component) | Ruff unavailable |
| ENV-02 | R4-04 (UI/browser component) | UI/browser environment limitations |
| ENV-03 | R4-05 | No verified baseline |

## 2. R4 explicit checks (D2)

| Check | Source location | Test | Status |
|-------|-----------------|------|--------|
| PEP 735 valid group | `capabilities.py::_toml_declares` | `test_dependency_group_valid` | VERIFIED |
| PEP 735 nested include-group | `capabilities.py::_collect_group` | `test_dependency_group_nested_include_group` | VERIFIED |
| PEP 735 missing group | `capabilities.py::_collect_group` | `test_dependency_group_missing_include_group_is_unknown` | VERIFIED |
| PEP 735 cycle protection | `capabilities.py::_collect_group` | `test_dependency_group_cycle_is_unknown` | VERIFIED |
| PEP 735 wrong include-group type | `capabilities.py::_collect_group` | `test_dependency_group_wrong_include_group_type_is_unknown` | VERIFIED |
| PEP 735 wrong group type | `capabilities.py::_toml_declares` | `test_dependency_group_wrong_group_type_is_unknown` | VERIFIED |
| PEP 735 mixed valid/invalid | `capabilities.py::_collect_group` | `test_dependency_group_mixed_valid_and_invalid_is_unknown` | VERIFIED |
| PEP 735 empty group | `capabilities.py::_collect_group` | `test_dependency_group_empty_is_not_declared` | VERIFIED |
| PEP 508 specifier/extras/marker | `capabilities.py::_requirement_name` | `test_pep508_specifier_is_recognized`, `test_pep508_extras_are_recognized`, `test_pep508_marker_is_recognized` | VERIFIED |
| PEP 508 options not names | `capabilities.py::_requirement_name` | `test_pep508_option_is_not_a_package_name`, `test_pep508_requirement_file_option_is_skipped` | VERIFIED |
| PEP 508 malformed | `capabilities.py::_requirement_name` | `test_pep508_malformed_is_unknown` | VERIFIED |
| Declaration path containment | `capabilities.py::_resolve_within_root` | `test_declaration_parent_traversal_is_rejected`, `test_declaration_absolute_outside_root_is_rejected`, `test_declaration_symlink_escape_is_rejected` | VERIFIED |
| No read outside root | `capabilities.py::_declaration_mentions` | `test_declaration_parent_traversal_is_rejected` (read spy) | VERIFIED |
| Malformed TOML no exception | `capabilities.py::_toml_declares` | `test_check_capability_does_not_raise_on_malformed_toml` | VERIFIED |
| Redaction of all listed fields | `result.py::to_dict` | `test_secret_in_capability_name_and_other_fields_is_redacted` | VERIFIED |
| No mutation on serialization | `result.py::to_dict` | `test_repeated_serialization_does_not_mutate_capability` | VERIFIED |
| Regression count rejection | `regression.py::validate` | `test_declared_errors_without_records_are_rejected`, `test_unknown_category_is_reported_and_not_reclassified` | VERIFIED |
| Mandatory/optional conservatism | `evaluator.py::evaluate` | `test_optional_gate_status_policy`, `test_mandatory_not_applicable_is_not_verified` | VERIFIED |
| Duplicate/unknown gate ids | `evaluator.py::evaluate` | `test_duplicate_gate_id_rejected`, `test_unknown_gate_id_rejected` | VERIFIED |
| Mandatory NOT_APPLICABLE not verified | `evaluator.py::evaluate` | `test_mandatory_not_applicable_is_not_verified` | VERIFIED |
| VWL requires evidence + limitation | `result.py::__post_init__` | `test_verified_with_limitations_requires_execution`, `..._requires_zero_exit`, `..._requires_concrete_limitation` | VERIFIED |

## 3. Open critical/high findings

- R4-04 (BLOCKED BY ENVIRONMENT): full regression, lint, UI and browser gates cannot pass without `httpx`, `streamlit`, `ruff` and missing evidence artifacts.
- R4-05 (NOT VERIFIED): no baseline exists to prove the 8 failures and 27 errors are pre-existing.

No critical or high implementation finding remains open within R4 scope.