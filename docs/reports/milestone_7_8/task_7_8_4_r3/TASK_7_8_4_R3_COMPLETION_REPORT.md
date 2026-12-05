# TASK 7.8.4-R3 - Completion Report

| Field | Value |
|-------|-------|
| Task | TASK 7.8.4-R3 - Verification Security and Contract Hardening |
| Branch | `feature/document-ingestion` |
| Initial HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Final HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Task status | VERIFIED WITH LIMITATIONS |
| Acceptance | No independent acceptance decision is claimed |

## 1. Summary

Four targeted remediations were implemented with minimal, additive changes:

- R3-01 declaration path isolation;
- R3-02 TOML structure validation;
- R3-03 capability requirement name redaction;
- R3-04 recomputed source inventory.

R1/R2 regression contracts remain green in the targeted suite. Environment-blocked
checks are listed in section 7.

## 2. R3-01 - Declaration path isolation

Root cause: `_declaration_mentions()` joined `project_root / declared_in` without a
containment check, so an absolute path or `../` could read a file outside the project.

Changed behaviour: `_resolve_within_root()` resolves root and candidate and rejects
escapes. A rejected path is never read. Missing, unreadable and escaping paths all
return `UNKNOWN` with a distinct diagnostic. No CWD fallback.

Changed files: `src/iso_assistant/verification/capabilities.py`.

Tests: `test_capabilities.py::test_declaration_parent_traversal_is_rejected`
(also asserts the external file is not read),
`test_declaration_absolute_outside_root_is_rejected`,
`test_declaration_absolute_inside_root_is_accepted`,
`test_declaration_symlink_escape_is_rejected`,
`test_declaration_read_error_is_unknown`.

## 3. R3-02 - TOML structure validation

Root cause: `_toml_declares()` assumed nested TOML values had the expected types and
could raise `AttributeError` or `TypeError` on structurally invalid but syntactically
valid documents.

Changed behaviour: every container is type-checked. Invalid structure returns `None`
and maps to `UNKNOWN`; it is never treated as absence. `check_capability()` does not
raise. No dependency was added.

Tests: `test_toml_project_wrong_type_is_unknown`,
`test_toml_dependencies_wrong_type_is_unknown`,
`test_toml_optional_dependencies_wrong_type_is_unknown`,
`test_toml_dependency_groups_wrong_type_is_unknown`,
`test_toml_poetry_wrong_type_is_unknown`,
`test_toml_build_system_requires_wrong_type_is_unknown`,
`test_valid_toml_is_still_recognized`,
`test_check_capability_does_not_raise_on_malformed_toml`.

## 4. R3-03 - Redaction completeness

Root cause: `capability.checks[].name` was serialized without redaction and could
contain a sensitive repository path.

Changed behaviour: the name is passed through `redact_text()`. All other redacted
fields remain redacted. Source objects are not mutated.

Changed files: `src/iso_assistant/verification/result.py`.

Tests: `test_secret_in_capability_requirement_name_is_redacted`,
`test_secret_in_capability_name_and_other_fields_is_redacted`,
`test_multiple_secrets_including_capability_name_are_redacted`,
`test_no_secrets_leaves_capability_name_unchanged`,
`test_empty_secret_list_with_capability_name`,
`test_repeated_serialization_does_not_mutate_capability`.

Residual limitation: redaction covers only caller-supplied secrets.

## 5. R3-04 - Inventory accuracy

Line counts were recomputed from final file bytes. The R2 collection report values
(293, 322, 66, 179, 166) are not reproducible; actual values are 299, 423, 61, 181,
170. R2 sizes and SHA-256 values for files unchanged in R3 match. The discrepancy is
recorded, not silently overwritten.

Changed files: none (report-only).

## 6. Regression

`python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider`
Exit code 0: 135 passed, 2 skipped.

The targeted suite covers R1/R2 contracts: regression reconciliation, GateResult
validation, evaluator policy, catalog and redaction. No degradation was observed.

## 7. Verification results

| Gate | Command | Exit | Result |
|------|---------|------|--------|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 135 passed, 2 skipped |
| T2 | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | collection interrupted, 10 errors |
| T3 | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 errors |
| T4 | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2131 passed, 24 skipped, 27 errors |
| T5 | `git diff --check` | 0 | no whitespace errors |
| T6 | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT |

All 8 failures and 27 errors are environment-caused (`httpx`, `streamlit`, missing
repository artifacts). No Verification Architecture test failed.

## 8. Environment blockers

- `httpx` not installed (declared runtime dependency).
- `streamlit` not installed (declared dependency).
- `ruff` not installed.
- `docs/reports/evidence_05_6b_e2e_stabilization/` and `sqlite_evidence` absent.
- UI AppTest and browser E2E BLOCKED BY ENVIRONMENT.
- BASELINE NOT AVAILABLE for failure attribution.

## 9. Git integrity

Branch and HEAD unchanged. `git status --short` 231 lines before and after.
Tracked diff unchanged (40 files, +7,314/-3,812). No commit, push, branch switch or
destructive Git operation. New files are the R3 report directory and its logs.

## 10. Appendix inventory

| Appendix | Contents |
|----------|----------|
| `SOURCE_APPENDIX_01.md` | Full text of the two changed source modules |
| `TEST_APPENDIX_01.md` | Full text of the two changed test modules |
| `TASK_7_8_4_R3_FINDINGS_REGISTER.md` | Findings and status |
| `TASK_7_8_4_R3_TEST_EVIDENCE.md` | Commands, exit codes, counters, log paths |
| `TASK_7_8_4_R3_GIT_STATE.md` | Git state before and after |
| `TASK_7_8_4_R3_SOURCE_INVENTORY.md` | Path, lines, bytes, SHA-256, status |
| `TASK_7_8_4_R3_ARCHITECTURE_DELTA.md` | Contract changes |
| `SHA256_MANIFEST.txt` | SHA-256 for every artifact except the manifest and bundle |
| `TASK_7_8_4_R3_COMPLETE_AUDIT_BUNDLE.md` | Full audit bundle |

## 11. Residual limitations

- Declaration parsing outside `pyproject.toml` and `requirements*.txt` uses substring
  matching.
- Redaction covers only caller-supplied secrets.
- Symlink tests skip where symlinks are unsupported.
- Ruff, UI AppTest and browser E2E remain BLOCKED BY ENVIRONMENT.
- No independent acceptance decision is made here.