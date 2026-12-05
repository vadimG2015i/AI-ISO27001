# TASK 7.8.4-R3 - Findings Register

| ID | Finding | Status | Evidence |
|----|---------|--------|----------|
| R3-01 | Declaration file paths were not confined to `project_root` | CLOSED | `capabilities.py::_resolve_within_root`, `_declaration_mentions`; `test_capabilities.py::test_declaration_parent_traversal_is_rejected`, `test_declaration_absolute_outside_root_is_rejected`, `test_declaration_absolute_inside_root_is_accepted`, `test_declaration_symlink_escape_is_rejected`, `test_declaration_read_error_is_unknown` |
| R3-02 | Structurally invalid TOML could raise `AttributeError`/`TypeError` or be read as absence | CLOSED | `capabilities.py::_toml_declares` type checks returning `None`; `test_capabilities.py::test_toml_project_wrong_type_is_unknown`, `test_toml_dependencies_wrong_type_is_unknown`, `test_toml_optional_dependencies_wrong_type_is_unknown`, `test_toml_dependency_groups_wrong_type_is_unknown`, `test_toml_poetry_wrong_type_is_unknown`, `test_toml_build_system_requires_wrong_type_is_unknown`, `test_check_capability_does_not_raise_on_malformed_toml` |
| R3-03 | `capability.checks[].name` was serialized without redaction | CLOSED | `result.py::to_dict`; `test_result.py::test_secret_in_capability_requirement_name_is_redacted`, `test_secret_in_capability_name_and_other_fields_is_redacted`, `test_multiple_secrets_including_capability_name_are_redacted`, `test_repeated_serialization_does_not_mutate_capability` |
| R3-04 | R2 source inventory line counts did not match the files | CLOSED | Recomputed from final files in `TASK_7_8_4_R3_SOURCE_INVENTORY.md`; R2 values were 293/322/66/179/166, actual 299/423/61/181/170 |
| R3-05 | Regression risk to R1/R2 contracts | CLOSED (no degradation observed) | `tests/unit/verification` 135 passed, 2 skipped; full regression shows no Verification failure |

## Partially closed

None.

## Unresolved

| ID | Finding | Reason |
|----|---------|--------|
| ENV-01 | Ruff lint not executed | `ruff` is not installed; BLOCKED BY ENVIRONMENT |
| ENV-02 | UI AppTest and browser E2E not executed | `streamlit` and `playwright` are not installed; BLOCKED BY ENVIRONMENT |
| ENV-03 | Attribution of full-regression failures | BASELINE NOT AVAILABLE |

## Not verified

| Item | Reason |
|------|--------|
| Independent acceptance | Performed by a separate auditor |
| Git provenance of the pre-existing working tree | No pre-task baseline commit exists |

## Notes on R3-04

The R2 `SOURCE_COLLECTION_COMPLETION_REPORT.md` line counts (293, 322, 66, 179, 166)
are not reproducible from the files. The R2 sizes and SHA-256 values do match the
files that were unchanged in R3. R3 recomputes every line count directly from the
final file bytes and records the discrepancy here rather than silently replacing
the earlier report.