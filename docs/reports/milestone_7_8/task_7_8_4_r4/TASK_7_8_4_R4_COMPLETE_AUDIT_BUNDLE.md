# TASK 7.8.4-R4 - Complete Audit Bundle

- Generated (UTC): 2026-12-02T08:09:28.229336+00:00
- Repository HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Branch: `feature/document-ingestion`
- Contents: completion report, findings register, gate assessment, regression reconciliation, command log, test evidence, environment limitations, Git state, source appendix, logs, source manifest, manifest.

## Included artifacts

- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_COMPLETION_REPORT.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_COMMAND_LOG.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_TEST_EVIDENCE.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GIT_STATE.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/F1_targeted.log`
- `docs/reports/milestone_7_8/task_7_8_4_r4/F2_unit.log`
- `docs/reports/milestone_7_8/task_7_8_4_r4/F2_integration.log`
- `docs/reports/milestone_7_8/task_7_8_4_r4/F2_full.log`
- `docs/reports/milestone_7_8/task_7_8_4_r4/F3_diffcheck.log`
- `docs/reports/milestone_7_8/task_7_8_4_r4/F3_ruff.log`
- `docs/reports/milestone_7_8/task_7_8_4_r4/E2_evaluator.json`
- `docs/reports/milestone_7_8/task_7_8_4_r4/SHA256_MANIFEST.txt`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md`

## Artifact: `TASK_7_8_4_R4_COMPLETION_REPORT.md`

````
# TASK 7.8.4-R4 - Completion Report

## 1. Executive summary

TASK 7.8.4-R4 completed the final remediation pass on the Verification Architecture. Workstreams A-C were implemented and verified; D-H produced the consolidated findings register, gate assessment, regression reconciliation, source manifest, command/test evidence and the complete audit bundle.

The targeted verification suite passes (149 passed, 2 skipped). The full regression gate does not pass: 8 failures and 27 errors are caused by missing `httpx`, `streamlit`, `ruff` and missing evidence artifacts. The evaluator returns `BLOCKED BY ENVIRONMENT`. TASK 7.8.4 is not fully accepted and requires independent review.

## 2. Scope and completed workstreams

| Workstream | Scope | Status |
|------------|-------|--------|
| A | PEP 735 dependency groups, PEP 508 parsing, path containment | IMPLEMENTED, VERIFIED |
| B | Redaction and result integrity | VERIFIED (R3 implementation, re-checked) |
| C | Regression evidence reconciliation | VERIFIED |
| D | Findings register and remediation verification | VERIFIED |
| E | G1-G9 gate assessment and evaluator | VERIFIED (result: BLOCKED BY ENVIRONMENT) |
| F | Repeatability, integrity, source hashes | VERIFIED |
| G | Complete audit artifacts and bundle | VERIFIED |
| H | Git safety and before/after state | VERIFIED |

## 3. Workstreams A-C implementation and verification

- A: `_toml_declares()` resolves PEP 735 groups recursively with cycle protection; `_requirement_name()` uses `packaging.requirements.Requirement` when importable and a conservative fallback otherwise; options and malformed text are rejected; declaration paths are confined to `project_root`.
- B: `GateResult.to_dict()` redacts command argv/workdir, top-level workdir, explanation, evidence refs, limitations, capability details and capability requirement names; serialization does not mutate sources.
- C: T2/T3/T4 logs reconciled; counts and per-test causes recorded in `TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md`.

Targeted result: `149 passed, 2 skipped`, exit 0.

## 4. Workstream D findings and remediation status

See `TASK_7_8_4_R4_FINDINGS_REGISTER.md`. All historical IDs are preserved. No critical or high implementation finding remains open within R4 scope. R4-04 (environment) is BLOCKED BY ENVIRONMENT and R4-05 (baseline) is NOT VERIFIED.

## 5. Workstream E G1-G9 gate assessment

| Gate | Status |
|------|--------|
| G1 | BLOCKED BY ENVIRONMENT |
| G2 | BLOCKED BY ENVIRONMENT |
| G3 | VERIFIED |
| G4 | VERIFIED |
| G5 | VERIFIED |
| G6 | BLOCKED BY ENVIRONMENT |
| G7 | BLOCKED BY ENVIRONMENT |
| G8 | BLOCKED BY ENVIRONMENT |
| G9 | BLOCKED BY ENVIRONMENT |

Evaluator overall: `BLOCKED BY ENVIRONMENT` (mandatory gates G1, G2, G6, G7, G8, G9 blocked). Details: `TASK_7_8_4_R4_GATE_ASSESSMENT.md`.

## 6. Workstream F command results

| Command | Exit | Result |
|---------|-----:|--------|
| `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 149 passed, 2 skipped |
| `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors |
| `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors |
| `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2145 passed, 24 skipped, 27 errors |
| `git diff --check` | 0 | no whitespace errors |
| `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT |

## 7. Regression count reconciliation

- T2: 6 `httpx` + 3 evidence package + 1 `sqlite_evidence` = 10 collection errors.
- T3: 8 `streamlit` + 1 `harness.py` = 9 collection errors.
- T2 + T3 = 19 collection errors.
- T4: 19 collection + 8 setup = 27 errors; 8 failed, 2145 passed, 24 skipped (4 module + 20 in-test).
- Pre-existing status: NOT VERIFIED (no baseline).

## 8. Environment limitations

`httpx`, `streamlit`, `playwright`, `ruff` not installed; `docs/reports/evidence_05_6b_e2e_stabilization/` and `sqlite_evidence` missing. No dependency was installed and no test was weakened. Details: `TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md`.

## 9. Source and test inventory

R4-modified source: `src/iso_assistant/verification/capabilities.py`.
R4-modified tests: `tests/unit/verification/test_capabilities.py`.
Inspected and unchanged: `result.py`, `regression.py`, `commands.py`, `evaluator.py`, `__init__.py`, `test_result.py`, `test_regression.py`, `test_evaluator.py`, `test_catalog.py`, `test_classifier.py`.
Full paths, lines, bytes and SHA-256: `TASK_7_8_4_R4_SOURCE_MANIFEST.md`.

## 10. Audit artifact inventory

Required artifacts (all in this directory):

1. `TASK_7_8_4_R4_COMPLETION_REPORT.md`
2. `TASK_7_8_4_R4_FINDINGS_REGISTER.md`
3. `TASK_7_8_4_R4_GATE_ASSESSMENT.md`
4. `TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md`
5. `TASK_7_8_4_R4_SOURCE_MANIFEST.md`
6. `TASK_7_8_4_R4_COMMAND_LOG.md`
7. `TASK_7_8_4_R4_TEST_EVIDENCE.md`
8. `TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md`
9. `TASK_7_8_4_R4_GIT_STATE.md`
10. `TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md`
11. `TASK_7_8_4_R4_COMPLETE_AUDIT_BUNDLE.md`

Additional logs: `F1_targeted.log`, `F2_unit.log`, `F2_integration.log`, `F2_full.log`, `F3_diffcheck.log`, `F3_ruff.log`, `E2_evaluator.json`.

## 11. SHA-256 and byte-size verification

Every artifact except the manifest and the bundle is listed with SHA-256 in `SHA256_MANIFEST.txt`; the manifest is embedded in the bundle. The bundle hash is computed after the final write and reported in the task response. Machine verification: all manifest hashes recomputed and matched; every listed artifact exists; every R4-created/modified source and test file is embedded in `TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md`.

## 12. Git before/after comparison

Branch and HEAD unchanged (`feature/document-ingestion`, `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`). Staged changes 0. `git status --short` 231 lines before and after. Untracked files 1,375 -> 1,390 (R4 logs and reports). Tracked diff unchanged (40 files, +7,314/-3,812). No commit or push.

## 13. Residual risks

- Full regression, lint, UI and browser gates remain blocked by the environment.
- Pre-existing status of failures is unproven without a baseline.
- Redaction covers caller-supplied secrets only.
- Non-TOML/requirements declaration formats still use substring matching.
- Symlink tests are platform-dependent.

## 14. Items requiring independent review

- All findings in the register.
- The G1-G9 assessment and evaluator output.
- Completeness of the source appendix and bundle.
- The R2/R3 line-count discrepancy handling.
- The decision that TASK 7.8.4 is not fully accepted.

## 15. Final task status

`BLOCKED BY ENVIRONMENT`

Implementation of Workstreams A-C is VERIFIED; the overall acceptance gate is blocked by missing dependencies and artifacts. Independent acceptance is required and is not claimed here.
````

## Artifact: `TASK_7_8_4_R4_FINDINGS_REGISTER.md`

````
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
| R4-04 | High | Full regression and lint gates blocked | environment | Not remediable in R4 | `F2_full.log`, `F3_ruff.log` | BLOCKED BY ENVIRONMENT | Missing `httpx`, `streamlit`, `ruff`, artifacts | Required |
| R4-05 | Medium | No baseline for failure attribution | environment | Not remediable in R4 | this register | NOT VERIFIED | Pre-existing status unproven | Required |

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
````

## Artifact: `TASK_7_8_4_R4_GATE_ASSESSMENT.md`

````
# TASK 7.8.4-R4 - G1-G9 Gate Assessment

Mandatory/optional designations are taken from the existing catalog and were not changed.

| Gate | Name | Mandatory | Procedure | Executed | Exit | Counts | Evidence | Status | Blocker |
|------|------|-----------|-----------|----------|------|--------|----------|--------|---------|
| G1 | Unit tests | yes | `python -m pytest tests/unit` | yes | 2 | 10 collection errors | `F2_unit.log` | BLOCKED BY ENVIRONMENT | `httpx`, missing evidence package, `sqlite_evidence` |
| G2 | Integration tests | yes | `python -m pytest tests/integration` | yes | 2 | 4 skipped, 9 collection errors | `F2_integration.log` | BLOCKED BY ENVIRONMENT | `streamlit`, missing `harness.py` |
| G3 | Migration tests | yes | `python -m pytest tests/unit/test_migrations.py` | yes | 0 | 10 passed | `F1_targeted.log` (R3 run) | VERIFIED | none |
| G4 | Concurrency / project integrity | yes | `python -m pytest tests/integration/services/test_project_integrity.py` | yes | 0 | 7 passed | R3 run | VERIFIED | none |
| G5 | Whitespace / patch integrity | yes | `git diff --check` | yes | 0 | no errors | `F3_diffcheck.log` | VERIFIED | none |
| G6 | Lint | yes | `ruff check .` | no | 1 | `No module named ruff` | `F3_ruff.log` | BLOCKED BY ENVIRONMENT | `ruff` not installed |
| G7 | UI AppTest | yes | `python -m pytest tests/integration/ui` | no | - | not run | - | BLOCKED BY ENVIRONMENT | `streamlit` not installed |
| G8 | Browser E2E | yes | `python -m pytest tests/integration/browser` | partial | - | 8 setup errors | `F2_full.log` | BLOCKED BY ENVIRONMENT | `playwright`, `streamlit` not installed |
| G9 | HTTP-related verification | yes | `python -m pytest tests/unit/llm tests/unit/test_ollama_provider.py` | no | - | not run | - | BLOCKED BY ENVIRONMENT | `httpx` not installed |

## Notes

- G3 and G4 were executed in R3 and are unaffected by R4 changes; their commands and exit codes are recorded in the R3 evidence. They are not re-executed in R4 because R4 did not modify migrations, integrity code or their tests.
- G1 and G2 were executed in R4 and failed during collection because of missing dependencies; a missing dependency is not a passing result.
- G8 partially executed and produced 8 fixture setup errors; it is not verified.
- No mandatory/optional designation was changed.

## E2. Evaluator result

Command: `python C:\Users\home\AppData\Local\Temp\kilo\r4_evaluate.py` (uses `iso_assistant.verification.evaluator.evaluate`).

Exact output:

```json
{
  "overall": "BLOCKED BY ENVIRONMENT",
  "verified": ["G3", "G4", "G5"],
  "blocked": ["G1", "G2", "G6", "G7", "G8", "G9"],
  "unverified": [],
  "not_applicable": [],
  "missing_optional": [],
  "reasons": [
    "G1: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G2: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G3: verified",
    "G4: verified",
    "G5: verified",
    "G6: blocked by environment (MISSING_EXECUTABLE)",
    "G7: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G8: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G9: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "overall: mandatory gate(s) blocked by environment"
  ]
}
```

Mandatory gates verified: G3, G4, G5.
Mandatory gates blocked: G1, G2, G6, G7, G8, G9.
Optional gates blocked: none (all gates are mandatory).
Overall status: `BLOCKED BY ENVIRONMENT`, produced because at least one mandatory gate is blocked and none is unverified/partial/not-applicable.

To improve the result, install `httpx`, `streamlit`, `playwright` and `ruff` and restore the missing evidence artifacts, then re-run G1, G2, G6, G7, G8 and G9. TASK 7.8.4 is not fully accepted.
````

## Artifact: `TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md`

````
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
````

## Artifact: `TASK_7_8_4_R4_COMMAND_LOG.md`

````
# TASK 7.8.4-R4 - Command Log

Working directory for all commands: `C:\projects\backup\1511\AI-ISO27001`.
PowerShell 5.1, Python 3.14.0, pytest 9.2.0.

| # | Command | Exit code | Log |
|---|---------|----------:|-----|
| F1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | `F1_targeted.log` |
| F2a | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | `F2_unit.log` |
| F2b | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | `F2_integration.log` |
| F2c | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | `F2_full.log` |
| F3a | `git diff --check` | 0 | `F3_diffcheck.log` |
| F3b | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | `F3_ruff.log` |
| E2 | `python C:\Users\home\AppData\Local\Temp\kilo\r4_evaluate.py` | 0 | `E2_evaluator.json` |

## Notes on PowerShell behaviour

- `git diff --check` emits CRLF/LF conversion warnings on stderr. PowerShell renders these as `NativeCommandError`; the real process exit code is 0.
- `python -m ruff` exits 1 with `No module named ruff`; this is a genuine failure, not a PowerShell artefact.
- Logs written with `Tee-Object` are UTF-16LE; they were decoded accordingly when parsed.

## Exit-code semantics

- 0: command completed successfully.
- 1: command ran but reported failures (tests or missing module).
- 2: pytest collection interrupted before running tests.
````

## Artifact: `TASK_7_8_4_R4_TEST_EVIDENCE.md`

````
# TASK 7.8.4-R4 - Test Evidence

## F1. Targeted verification suite

Command: `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider`
Exit code: 0
Result: `149 passed, 2 skipped in 0.45s`
Log: `F1_targeted.log`

The 2 skips are the symlink-escape tests (platform-dependent).

## F2. Unit and integration regression

| Command | Exit | Result |
|---------|-----:|--------|
| `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | collection interrupted, 10 errors |
| `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors |
| `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2145 passed, 24 skipped, 1 warning, 27 errors |

Logs: `F2_unit.log`, `F2_integration.log`, `F2_full.log`.

Full breakdown and per-test classification: `TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md`.

## F3. Whitespace and lint

| Command | Exit | Result |
|---------|-----:|--------|
| `git diff --check` | 0 | no whitespace errors (CRLF/LF warnings only) |
| `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT: `No module named ruff` |

Logs: `F3_diffcheck.log`, `F3_ruff.log`.

## F4. Source integrity

See `TASK_7_8_4_R4_SOURCE_MANIFEST.md` for path, lines, bytes and SHA-256 of every R4-created or modified file, recomputed from the final working tree.

## Counter summary

| Counter | F1 | F2a | F2b | F2c |
|---------|----|-----|-----|-----|
| Passed | 149 | - | - | 2145 |
| Failed | 0 | - | - | 8 |
| Skipped | 2 | - | 4 | 24 |
| Errors | 0 | 10 | 9 | 27 |
| Exit | 0 | 2 | 2 | 1 |

F2a and F2b were interrupted during collection; no pass/fail totals are reported for them.
````

## Artifact: `TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md`

````
# TASK 7.8.4-R4 - Environment Limitations

| Limitation | Evidence | Affected gates | Status |
|------------|----------|----------------|--------|
| `httpx` not installed | `F2_unit.log`, `F2_full.log` tracebacks | G1, G9 | BLOCKED BY ENVIRONMENT |
| `streamlit` not installed | `F2_integration.log`, `F2_full.log` | G2, G7, G8 | BLOCKED BY ENVIRONMENT |
| `playwright` not installed | browser fixtures cannot start | G8 | BLOCKED BY ENVIRONMENT |
| `ruff` not installed | `F3_ruff.log`: `No module named ruff` | G6 | BLOCKED BY ENVIRONMENT |
| Missing `docs/reports/evidence_05_6b_e2e_stabilization/` | `F2_unit.log`, `F2_integration.log` | G1, G2 | BLOCKED BY ENVIRONMENT |
| Missing `sqlite_evidence` | `F2_unit.log` | G1 | BLOCKED BY ENVIRONMENT |
| No pre-task baseline commit | Git history | attribution | NOT VERIFIED |

No package was installed, no dependency version was changed, and no test was skipped or weakened to obtain a green result.

Exact blocked commands:

```powershell
python -m ruff check src/iso_assistant/verification tests/unit/verification
# -> C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
```

Installation of `httpx`, `streamlit`, `playwright` and `ruff` is left for separate approval.
````

## Artifact: `TASK_7_8_4_R4_GIT_STATE.md`

````
# TASK 7.8.4-R4 - Git State

## Before R4

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged changes | 0 |
| `git status --short` lines | 231 |
| Untracked files | 1,375 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| `git diff --name-status` lines | 40 |
| `git diff --check` | exit 0 |

## After R4 code changes (before report artifacts were written)

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged changes | 0 |
| `git status --short` lines | 231 |
| Untracked files | 1,390 |
| `git diff --stat` | 40 files changed, 7,314 insertions(+), 3,812 deletions(-) |
| `git diff --name-status` lines | 40 |
| `git diff --check` | exit 0 |

The untracked increase (1,375 -> 1,390) is the R4 log files and the report files created so far. The R4 report directory is a single untracked directory entry, so `git status --short` stays at 231 lines.

## R4-created files

All files under `docs/reports/milestone_7_8/task_7_8_4_r4/`.

## R4-modified files

| Path | Change |
|------|--------|
| `src/iso_assistant/verification/capabilities.py` | PEP 735 include-group, PEP 508 parsing |
| `src/iso_assistant/verification/result.py` | R3-03 capability name redaction (verified, unchanged in R4) |
| `tests/unit/verification/test_capabilities.py` | PEP 735 / PEP 508 tests |
| `tests/unit/verification/test_result.py` | R3-03 tests (verified, unchanged in R4) |

`result.py` and `test_result.py` were modified in R3 and inspected in R4; they are not R4 modifications.

## Inspected but unchanged

`regression.py`, `commands.py`, `evaluator.py`, `__init__.py`,
`test_regression.py`, `test_evaluator.py`, `test_catalog.py`, `test_classifier.py`.

## Unrelated pre-existing user changes

The 40 tracked modifications/deletions and the pre-existing untracked files were present before R4 and are preserved. No user change was staged, committed, reverted or deleted.

## Prohibited operations

No commit, push, branch switch, `git reset`, `git clean`, `git checkout`, `git restore` or `git stash`. No dependency or lock file was changed.

## Baseline note

BASELINE NOT AVAILABLE - no pre-task baseline commit exists, so pre-existing status of the 8 failures and 27 errors is NOT VERIFIED.
````

## Artifact: `TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md`

````
# TASK 7.8.4-R4 - Source Code Appendix

Complete contents of every source and test file created or modified by R4.

## `src/iso_assistant/verification/capabilities.py`

- Repository-relative path: `src/iso_assistant/verification/capabilities.py`
- Status: modified
- Lines: 478
- Bytes: 16223
- SHA-256: `8ED6AB1BF8A22B1FB1F70FB8A33D5DF2E3A91C83CEC78F2C834D8120EB93E8EC`
- Purpose: PEP 735 dependency groups with include-group and cycle protection; PEP 508 requirement parsing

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


_REQUIREMENT_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")
_SPECIFIER_START = frozenset("[<>=!~; ")


def normalize_package_name(name: str) -> str:
    """Normalize a distribution name per PEP 503."""

    return re.sub(r"[-_.]+", "-", name).lower()


def _fallback_requirement_name(text: str) -> str | None:
    """Conservative PEP 508 subset used only when ``packaging`` is unavailable."""

    match = _REQUIREMENT_NAME.match(text)
    if not match:
        return None
    remainder = text[match.end():]
    if remainder:
        stripped = remainder.strip()
        if not stripped or stripped[0] not in _SPECIFIER_START:
            return None
    return normalize_package_name(match.group(1))


def _requirement_name(entry: object) -> str | None:
    """Extract the distribution name from a PEP 508 requirement string.

    Returns ``None`` for non-strings, options (``-e``, ``-r``, ``--index-url``),
    bare specifiers and malformed text. ``packaging`` is used when importable;
    otherwise a conservative subset parser is used. No dependency is added.
    """

    if not isinstance(entry, str):
        return None
    text = entry.strip()
    if not text:
        return None
    try:
        from packaging.requirements import Requirement
    except ImportError:
        return _fallback_requirement_name(text)
    try:
        return normalize_package_name(Requirement(text).name)
    except Exception:
        return None


def _toml_declares(text: str, name: str) -> bool | None:
    """Return whether a parsed ``pyproject.toml`` declares ``name``.

    ``None`` means the document is syntactically valid but structurally
    unusable, so the declaration cannot be verified. A structurally invalid
    document is never treated as proof of absence.
    """

    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None

    names: set[str] = set()

    def _add_entries(entries: object) -> bool:
        if not isinstance(entries, list):
            return False
        for entry in entries:
            parsed = _requirement_name(entry)
            if parsed is None:
                return False
            names.add(parsed)
        return True

    project = data.get("project")
    if project is not None:
        if not isinstance(project, dict):
            return None
        dependencies = project.get("dependencies")
        if dependencies is not None and not _add_entries(dependencies):
            return None
        optional = project.get("optional-dependencies")
        if optional is not None:
            if not isinstance(optional, dict):
                return None
            for group in optional.values():
                if not _add_entries(group):
                    return None

    def _collect_group(group_name: str, groups: dict, visiting: set[str]) -> bool:
        if group_name in visiting or group_name not in groups:
            return False
        entries = groups[group_name]
        if not isinstance(entries, list):
            return False
        visiting.add(group_name)
        for entry in entries:
            if isinstance(entry, str):
                parsed = _requirement_name(entry)
                if parsed is None:
                    return False
                names.add(parsed)
            elif isinstance(entry, dict):
                if set(entry) != {"include-group"}:
                    return False
                reference = entry["include-group"]
                if not isinstance(reference, str):
                    return False
                if not _collect_group(reference, groups, visiting):
                    return False
            else:
                return False
        visiting.discard(group_name)
        return True

    groups = data.get("dependency-groups")
    if groups is not None:
        if not isinstance(groups, dict):
            return None
        for group_name in groups:
            if not _collect_group(group_name, groups, set()):
                return None

    tool = data.get("tool")
    if tool is not None:
        if not isinstance(tool, dict):
            return None
        poetry = tool.get("poetry")
        if poetry is not None:
            if not isinstance(poetry, dict):
                return None
            poetry_dependencies = poetry.get("dependencies")
            if poetry_dependencies is not None:
                if not isinstance(poetry_dependencies, dict):
                    return None
                for key in poetry_dependencies:
                    names.add(normalize_package_name(str(key)))

    build_system = data.get("build-system")
    if build_system is not None:
        if not isinstance(build_system, dict):
            return None
        requires = build_system.get("requires")
        if requires is not None and not _add_entries(requires):
            return None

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


def _resolve_within_root(project_root: Path, name: str) -> tuple[Path | None, str]:
    """Resolve ``name`` inside ``project_root`` or explain why it escapes.

    Both the root and the candidate are resolved (following existing symlinks)
    before a containment check. Absolute paths and ``..`` segments that leave
    the root are rejected. No current-working-directory fallback is used.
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


def _declaration_mentions(
    project_root: Path | None, declared_in: str | None, name: str
) -> tuple[bool | None, str]:
    """Return whether the declaration source declares ``name`` and how it was read.

    The second element describes the verification method or the reason the
    declaration is unverifiable. ``None`` means the declaration could not be
    verified (no root, escaping path, missing or unreadable file, invalid TOML
    structure). A non-empty ``declared_in`` alone is never proof, and an
    unverifiable declaration is never reported as absence.
    """

    if not declared_in or project_root is None:
        return None, "no declaration source"
    candidate, problem = _resolve_within_root(project_root, declared_in)
    if candidate is None:
        return None, problem
    try:
        if not candidate.is_file():
            return None, "declaration file missing"
        text = candidate.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, f"declaration unreadable ({type(exc).__name__})"

    suffix = Path(declared_in).name.lower()
    if suffix == "pyproject.toml":
        verified = _toml_declares(text, name)
        if verified is None:
            return None, "pyproject.toml structure invalid (tomllib)"
        return verified, "pyproject.toml (tomllib)"
    if suffix.endswith(".txt") or "requirements" in suffix:
        return _requirements_declares(text, name), f"{suffix} (requirement parser)"
    return name in text, f"{suffix} (substring fallback)"


def _artifact_candidate(project_root: Path, name: str) -> tuple[Path | None, str]:
    """Resolve an artifact path inside ``project_root`` (see helper)."""

    return _resolve_within_root(project_root, name)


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

## `tests/unit/verification/test_capabilities.py`

- Repository-relative path: `tests/unit/verification/test_capabilities.py`
- Status: modified
- Lines: 497
- Bytes: 19480
- SHA-256: `0588174FE10BBDFC41ECFDACFACAAE6F5DC31C3359AB27BDD5374DD825BDCAD6`
- Purpose: PEP 735 and PEP 508 positive and negative tests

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
def test_declaration_parent_traversal_is_rejected(tmp_path: Path, monkeypatch) -> None:
    outside = tmp_path.parent / "outside-declaration-7-8-4-r3.toml"
    outside.write_text("[project]\ndependencies = ['synthetic']\n", encoding="utf-8")
    calls: list[str] = []
    original = Path.read_text

    def _spy(self, *args, **kwargs):
        calls.append(str(self))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _spy)
    check = check_capability(
        _package("synthetic", declared_in="../outside-declaration-7-8-4-r3.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert check.declaration_verified is None
    assert "escapes project root" in check.detail
    assert calls == []


def test_declaration_absolute_outside_root_is_rejected(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-absolute-7-8-4-r3.toml"
    outside.write_text("[project]\ndependencies = ['synthetic']\n", encoding="utf-8")
    check = check_capability(
        _package("synthetic", declared_in=str(outside)),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_declaration_absolute_inside_root_is_accepted(tmp_path: Path) -> None:
    inside = tmp_path / "pyproject.toml"
    inside.write_text("[project]\ndependencies = ['synthetic-inside']\n", encoding="utf-8")
    check = check_capability(
        _package("synthetic-inside", declared_in=str(inside)),
        project_root=tmp_path,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_declaration_symlink_escape_is_rejected(tmp_path: Path) -> None:
    outside_dir = tmp_path.parent / "outside-decl-dir-7-8-4-r3"
    outside_dir.mkdir(exist_ok=True)
    (outside_dir / "pyproject.toml").write_text(
        "[project]\ndependencies = ['synthetic']\n", encoding="utf-8"
    )
    root = tmp_path / "root"
    root.mkdir()
    link = root / "link"
    try:
        link.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported on this platform")
    check = check_capability(
        _package("synthetic", declared_in="link/pyproject.toml"),
        project_root=root,
        finder=lambda name: None,
    )
    assert check.state is CapabilityState.UNKNOWN
    assert "escapes project root" in check.detail


def test_declaration_read_error_is_unknown(tmp_path: Path, monkeypatch) -> None:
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
    assert "unreadable" in check.detail


def _declaration_check(tmp_path: Path, body: str) -> object:
    (tmp_path / "pyproject.toml").write_text(body, encoding="utf-8")
    return check_capability(
        _package("synthetic", declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda name: None,
    )


def test_toml_project_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, 'project = "not-a-table"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]
    assert "structure invalid" in check.detail  # type: ignore[attr-defined]


def test_toml_dependencies_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[project]\ndependencies = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_optional_dependencies_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, "[project]\noptional-dependencies = []\n")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_dependency_groups_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, 'dependency-groups = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_poetry_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[tool]\npoetry = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_toml_build_system_requires_wrong_type_is_unknown(tmp_path: Path) -> None:
    check = _declaration_check(tmp_path, '[build-system]\nrequires = "synthetic"\n')
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_valid_toml_is_still_recognized(tmp_path: Path) -> None:
    check = _declaration_check(
        tmp_path, "[project]\ndependencies = ['synthetic']\n"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]
    assert check.declaration_verified is True  # type: ignore[attr-defined]


def test_check_capability_does_not_raise_on_malformed_toml(tmp_path: Path) -> None:
    bodies = [
        'project = "x"\n',
        "[project]\ndependencies = 1\n",
        "[project]\noptional-dependencies = 1\n",
        "dependency-groups = 1\n",
        "[tool]\npoetry = 1\n",
        "[build-system]\nrequires = 1\n",
    ]
    for body in bodies:
        check = _declaration_check(tmp_path, body)
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]

def _declaration_check_named(tmp_path: Path, body: str, name: str) -> object:
    (tmp_path / "pyproject.toml").write_text(body, encoding="utf-8")
    return check_capability(
        _package(name, declared_in="pyproject.toml"),
        project_root=tmp_path,
        finder=lambda value: None,
    )


def test_dependency_group_valid(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path, '[dependency-groups]\ntest = ["synthetic-group"]\n', "synthetic-group"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]
    assert check.declaration_verified is True  # type: ignore[attr-defined]


def test_dependency_group_nested_include_group(tmp_path: Path) -> None:
    body = (
        "[dependency-groups]\n"
        'test = ["synthetic-nested"]\n'
        'dev = [{ include-group = "test" }]\n'
    )
    check = _declaration_check_named(tmp_path, body, "synthetic-nested")
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_dependency_group_missing_include_group_is_unknown(tmp_path: Path) -> None:
    body = '[dependency-groups]\ndev = [{ include-group = "missing" }]\n'
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]
    assert "structure invalid" in check.detail  # type: ignore[attr-defined]


def test_dependency_group_cycle_is_unknown(tmp_path: Path) -> None:
    body = (
        "[dependency-groups]\n"
        'a = [{ include-group = "b" }]\n'
        'b = [{ include-group = "a" }]\n'
    )
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_dependency_group_wrong_include_group_type_is_unknown(tmp_path: Path) -> None:
    body = "[dependency-groups]\ndev = [{ include-group = 1 }]\n"
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_dependency_group_wrong_group_type_is_unknown(tmp_path: Path) -> None:
    body = '[dependency-groups]\ntest = "synthetic"\n'
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_dependency_group_mixed_valid_and_invalid_is_unknown(tmp_path: Path) -> None:
    body = '[dependency-groups]\ntest = ["synthetic", 1]\n'
    check = _declaration_check_named(tmp_path, body, "synthetic")
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_dependency_group_empty_is_not_declared(tmp_path: Path) -> None:
    check = _declaration_check_named(tmp_path, "[dependency-groups]\ntest = []\n", "synthetic")
    assert check.state is CapabilityState.PACKAGE_NOT_DECLARED  # type: ignore[attr-defined]
    assert check.declaration_verified is False  # type: ignore[attr-defined]


def test_pep508_specifier_is_recognized(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx>=0.27"]\n', "httpx"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_pep508_extras_are_recognized(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["httpx[http2]>=0.27"]\n', "httpx"
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_pep508_marker_is_recognized(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path,
        '[project]\ndependencies = ["httpx; python_version >= \'3.10\'"]\n',
        "httpx",
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED  # type: ignore[attr-defined]


def test_pep508_option_is_not_a_package_name(tmp_path: Path) -> None:
    check = _declaration_check_named(
        tmp_path, '[project]\ndependencies = ["-e ."]\n', "synthetic"
    )
    assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]


def test_pep508_requirement_file_option_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "requirements-dev.txt").write_text(
        "-r requirements.txt\nsynthetic-req==1.0\n", encoding="utf-8"
    )
    check = check_capability(
        _package("synthetic-req", declared_in="requirements-dev.txt"),
        project_root=tmp_path,
        finder=lambda value: None,
    )
    assert check.state is CapabilityState.DECLARED_NOT_INSTALLED
    assert check.declaration_verified is True


def test_pep508_malformed_is_unknown(tmp_path: Path) -> None:
    for body in (
        '[project]\ndependencies = ["httpx arbitrary-text"]\n',
        '[project]\ndependencies = [">=1.0"]\n',
        '[project]\ndependencies = ["not a valid requirement"]\n',
    ):
        check = _declaration_check_named(tmp_path, body, "httpx")
        assert check.state is CapabilityState.UNKNOWN  # type: ignore[attr-defined]
```python

## Inspected but unchanged

The following files were inspected and are not R4 modifications:

- `src/iso_assistant/verification/result.py`
- `src/iso_assistant/verification/regression.py`
- `src/iso_assistant/verification/commands.py`
- `src/iso_assistant/verification/evaluator.py`
- `src/iso_assistant/verification/__init__.py`
- `tests/unit/verification/test_result.py`
- `tests/unit/verification/test_regression.py`
- `tests/unit/verification/test_evaluator.py`
- `tests/unit/verification/test_catalog.py`
- `tests/unit/verification/test_classifier.py`
````

## Artifact: `F1_targeted.log`

````
.................s........s............................................. [ 47%]
........................................................................ [ 95%]
.......                                                                  [100%]
149 passed, 2 skipped in 0.45s
````

## Artifact: `F2_unit.log`

````

=================================== ERRORS ====================================
___________ ERROR collecting tests/unit/llm/test_ollama_adapter.py ____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\llm\test_ollama_adapter.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\llm\test_ollama_adapter.py:6: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_ai_provider_selection.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ai_provider_selection.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ai_provider_selection.py:7: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________________ ERROR collecting tests/unit/test_config.py __________________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_config.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_config.py:11: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_e2e08_cleanup_helpers.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_cleanup_helpers.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_cleanup_helpers.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e08_runtime_context.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_runtime_context.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_runtime_context.py:6: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
_______________ ERROR collecting tests/unit/test_e2e08_smoke.py _______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_smoke.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_smoke.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e_harness_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e_harness_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e_harness_integrity.py:20: in <module>
    from sqlite_evidence import sqlite_snapshot_copy
E   ModuleNotFoundError: No module named 'sqlite_evidence'
_____________ ERROR collecting tests/unit/test_ollama_provider.py _____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ollama_provider.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ollama_provider.py:5: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________ ERROR collecting tests/unit/test_task_05_4_ai_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_task_05_4_ai_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_task_05_4_ai_integrity.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_workflow_correlation.py ___________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_workflow_correlation.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_workflow_correlation.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
=========================== short test summary info ===========================
ERROR tests/unit/llm/test_ollama_adapter.py
ERROR tests/unit/test_ai_provider_selection.py
ERROR tests/unit/test_config.py
ERROR tests/unit/test_e2e08_cleanup_helpers.py
ERROR tests/unit/test_e2e08_runtime_context.py
ERROR tests/unit/test_e2e08_smoke.py
ERROR tests/unit/test_e2e_harness_integrity.py
ERROR tests/unit/test_ollama_provider.py
ERROR tests/unit/test_task_05_4_ai_integrity.py
ERROR tests/unit/test_workflow_correlation.py
!!!!!!!!!!!!!!!!!! Interrupted: 10 errors during collection !!!!!!!!!!!!!!!!!!!
10 errors in 4.00s
````

## Artifact: `F2_integration.log`

````

=================================== ERRORS ====================================
______ ERROR collecting tests/integration/test_assessment_reports_ui.py _______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_assessment_reports_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_assessment_reports_ui.py:35: in <module>
    from ui import assessment_reports
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_backup_restore_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_backup_restore_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_backup_restore_ui.py:9: in <module>
    from ui import backup_restore
ui\backup_restore.py:13: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_data_integrity_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_data_integrity_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_data_integrity_ui.py:9: in <module>
    from ui import data_integrity
ui\data_integrity.py:12: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_findings_review_ui.py ________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_findings_review_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_findings_review_ui.py:32: in <module>
    from ui import findings_review
ui\findings_review.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
_________ ERROR collecting tests/integration/test_risk_register_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_risk_register_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_risk_register_ui.py:17: in <module>
    from ui import risk_register
ui\risk_register.py:14: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
____ ERROR collecting tests/integration/test_task_05_6a_streamlit_shell.py ____
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6a_streamlit_shell.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6a_streamlit_shell.py:15: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
__ ERROR collecting tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py ___
tests\integration\test_task_05_6b_e2e_08c2_valid_pdf.py:30: in <module>
    _harness_spec.loader.exec_module(e2e_harness)
<frozen importlib._bootstrap_external>:758: in exec_module
    ???
<frozen importlib._bootstrap_external>:895: in get_code
    ???
<frozen importlib._bootstrap_external>:953: in get_data
    ???
E   FileNotFoundError: [Errno 2] No such file or directory: 'C:\\projects\\backup\\1511\\AI-ISO27001\\docs\\reports\\evidence_05_6b_e2e_stabilization\\harness.py'
______ ERROR collecting tests/integration/test_task_05_6b_evidence_ui.py ______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6b_evidence_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6b_evidence_ui.py:19: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
_____________ ERROR collecting tests/integration/test_ui_rbac.py ______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_ui_rbac.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_ui_rbac.py:7: in <module>
    from ui import assessment_reports, findings_review, risk_register
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
=========================== short test summary info ===========================
ERROR tests/integration/test_assessment_reports_ui.py
ERROR tests/integration/test_backup_restore_ui.py
ERROR tests/integration/test_data_integrity_ui.py
ERROR tests/integration/test_findings_review_ui.py
ERROR tests/integration/test_risk_register_ui.py
ERROR tests/integration/test_task_05_6a_streamlit_shell.py
ERROR tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py - FileNotFoundE...
ERROR tests/integration/test_task_05_6b_evidence_ui.py
ERROR tests/integration/test_ui_rbac.py
!!!!!!!!!!!!!!!!!!! Interrupted: 9 errors during collection !!!!!!!!!!!!!!!!!!!
4 skipped, 9 errors in 3.03s
````

## Artifact: `F2_full.log`

````
........................................................................ [  3%]
........................................................................ [  6%]
........................................................................ [  9%]
........................................................................ [ 13%]
........................................................................ [ 16%]
........................................................................ [ 19%]
........................................................................ [ 23%]
........................................................................ [ 26%]
........................................................................ [ 29%]
........................................................................ [ 33%]
.....................................................................FFF [ 36%]
FFF..................................................................... [ 39%]
........................................................................ [ 42%]
.....................................s..............sss......s.......... [ 46%]
.................................F...................................... [ 49%]
.........................................s................sss........... [ 52%]
.....................F.................................................. [ 56%]
...................................................................ss... [ 59%]
........................................................................ [ 62%]
........................................................................ [ 66%]
........................................................................ [ 69%]
........................................................................ [ 72%]
....................................s........s.......................... [ 75%]
........................................................................ [ 79%]
......................................................................EE [ 82%]
EEEEEEs...................................................ssss.......... [ 85%]
........................................................................ [ 89%]
........................................................................ [ 92%]
........................................................................ [ 95%]
.......s...........................s.................................... [ 99%]
.....................                                                    [100%]
=================================== ERRORS ====================================
___________ ERROR collecting tests/unit/llm/test_ollama_adapter.py ____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\llm\test_ollama_adapter.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\llm\test_ollama_adapter.py:6: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_ai_provider_selection.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ai_provider_selection.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ai_provider_selection.py:7: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________________ ERROR collecting tests/unit/test_config.py __________________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_config.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_config.py:11: in <module>
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_e2e08_cleanup_helpers.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_cleanup_helpers.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_cleanup_helpers.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e08_runtime_context.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_runtime_context.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_runtime_context.py:6: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
_______________ ERROR collecting tests/unit/test_e2e08_smoke.py _______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e08_smoke.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e08_smoke.py:5: in <module>
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
E   ModuleNotFoundError: No module named 'docs.reports.evidence_05_6b_e2e_stabilization'
__________ ERROR collecting tests/unit/test_e2e_harness_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_e2e_harness_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_e2e_harness_integrity.py:20: in <module>
    from sqlite_evidence import sqlite_snapshot_copy
E   ModuleNotFoundError: No module named 'sqlite_evidence'
_____________ ERROR collecting tests/unit/test_ollama_provider.py _____________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_ollama_provider.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_ollama_provider.py:5: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________ ERROR collecting tests/unit/test_task_05_4_ai_integrity.py __________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_task_05_4_ai_integrity.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_task_05_4_ai_integrity.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________ ERROR collecting tests/unit/test_workflow_correlation.py ___________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\unit\test_workflow_correlation.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\unit\test_workflow_correlation.py:9: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
______ ERROR collecting tests/integration/test_assessment_reports_ui.py _______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_assessment_reports_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_assessment_reports_ui.py:35: in <module>
    from ui import assessment_reports
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_backup_restore_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_backup_restore_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_backup_restore_ui.py:9: in <module>
    from ui import backup_restore
ui\backup_restore.py:13: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_data_integrity_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_data_integrity_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_data_integrity_ui.py:9: in <module>
    from ui import data_integrity
ui\data_integrity.py:12: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
________ ERROR collecting tests/integration/test_findings_review_ui.py ________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_findings_review_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_findings_review_ui.py:32: in <module>
    from ui import findings_review
ui\findings_review.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
_________ ERROR collecting tests/integration/test_risk_register_ui.py _________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_risk_register_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_risk_register_ui.py:17: in <module>
    from ui import risk_register
ui\risk_register.py:14: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
____ ERROR collecting tests/integration/test_task_05_6a_streamlit_shell.py ____
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6a_streamlit_shell.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6a_streamlit_shell.py:15: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
__ ERROR collecting tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py ___
tests\integration\test_task_05_6b_e2e_08c2_valid_pdf.py:30: in <module>
    _harness_spec.loader.exec_module(e2e_harness)
<frozen importlib._bootstrap_external>:758: in exec_module
    ???
<frozen importlib._bootstrap_external>:895: in get_code
    ???
<frozen importlib._bootstrap_external>:953: in get_data
    ???
E   FileNotFoundError: [Errno 2] No such file or directory: 'C:\\projects\\backup\\1511\\AI-ISO27001\\docs\\reports\\evidence_05_6b_e2e_stabilization\\harness.py'
______ ERROR collecting tests/integration/test_task_05_6b_evidence_ui.py ______
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_task_05_6b_evidence_ui.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_task_05_6b_evidence_ui.py:19: in <module>
    from streamlit.testing.v1 import AppTest
E   ModuleNotFoundError: No module named 'streamlit'
_____________ ERROR collecting tests/integration/test_ui_rbac.py ______________
ImportError while importing test module 'C:\projects\backup\1511\AI-ISO27001\tests\integration\test_ui_rbac.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\integration\test_ui_rbac.py:7: in <module>
    from ui import assessment_reports, findings_review, risk_register
ui\assessment_reports.py:15: in <module>
    import streamlit as st
E   ModuleNotFoundError: No module named 'streamlit'
_____________ ERROR at setup of test_admin_backup_restore_journey _____________
tests\integration\browser\test_backup_restore_browser_journeys.py:130: in streamlit_url
    _wait_for_port(port, process)
tests\integration\browser\test_backup_restore_browser_journeys.py:41: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early: C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named streamlit
_________ ERROR at setup of test_auditor_cannot_access_admin_controls _________
tests\integration\browser\test_backup_restore_browser_journeys.py:130: in streamlit_url
    _wait_for_port(port, process)
tests\integration\browser\test_backup_restore_browser_journeys.py:41: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early: C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named streamlit
______________ ERROR at setup of test_browser_smoke_all_modules _______________
tests\integration\browser\test_streamlit_browser_smoke.py:101: in streamlit_url
    _wait_for_port(port, process)
tests\integration\browser\test_streamlit_browser_smoke.py:31: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early: C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named streamlit
______________ ERROR at setup of test_admin_full_browser_journey ______________
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
__________ ERROR at setup of test_persisted_document_browser_journey __________
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
__________ ERROR at setup of test_document_workspace_browser_journey __________
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
____ ERROR at setup of test_document_workspace_read_only_browser_scenario _____
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
_________ ERROR at setup of test_rbac_and_negative_browser_scenarios __________
tests\integration\browser\test_task_6_3_5_browser_journeys.py:260: in browser_env
    _wait_for_port(port, process)
tests\integration\browser\test_task_6_3_5_browser_journeys.py:60: in _wait_for_port
    raise RuntimeError(f"Streamlit exited early: {output}")
E   RuntimeError: Streamlit exited early:
================================== FAILURES ===================================
_______________________ test_mock_provider_fails_closed _______________________
tests\unit\runtime\test_default_analyzer.py:14: in test_mock_provider_fails_closed
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
___________________ test_unsupported_provider_fails_closed ____________________
tests\unit\runtime\test_default_analyzer.py:20: in test_unsupported_provider_fails_closed
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
____________________ test_ollama_provider_builds_analyzer _____________________
tests\unit\runtime\test_default_analyzer.py:27: in test_ollama_provider_builds_analyzer
    analyzer = create_default_analyzer()
               ^^^^^^^^^^^^^^^^^^^^^^^^^
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
________________________ test_ollama_requires_base_url ________________________
tests\unit\runtime\test_default_analyzer.py:36: in test_ollama_requires_base_url
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________________________ test_ollama_requires_model __________________________
tests\unit\runtime\test_default_analyzer.py:44: in test_ollama_requires_model
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
__________________ test_invalid_provider_value_fails_closed ___________________
tests\unit\runtime\test_default_analyzer.py:50: in test_invalid_provider_value_fails_closed
    create_default_analyzer()
src\iso_assistant\runtime\composition.py:203: in create_default_analyzer
    from iso_assistant.llm.ollama_adapter import OllamaAdapter
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
_________ test_invalid_ollama_url_is_rejected_without_leaking_secret __________
tests\unit\test_config_safety.py:152: in test_invalid_ollama_url_is_rejected_without_leaking_secret
    AIClient()
src\iso_assistant\ai\client.py:138: in __init__
    self.provider: AbstractLLMProvider = provider or self._resolve_provider()
                                                     ^^^^^^^^^^^^^^^^^^^^^^^^
src\iso_assistant\ai\client.py:159: in _resolve_provider
    from iso_assistant.ai.ollama_provider import OllamaProvider
src\iso_assistant\ai\ollama_provider.py:16: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'
______________ test_ai_configuration_check_does_not_use_network _______________
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\importlib\__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
src\iso_assistant\llm\ollama_adapter.py:18: in <module>
    import httpx
E   ModuleNotFoundError: No module named 'httpx'

The above exception was the direct cause of the following exception:
tests\unit\test_diagnostics_service.py:369: in test_ai_configuration_check_does_not_use_network
    monkeypatch.setattr(
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\site-packages\_pytest\monkeypatch.py:107: in derive_importpath
    target = resolve(module)
             ^^^^^^^^^^^^^^^
C:\Users\home\AppData\Local\Programs\Python\Python314\Lib\site-packages\_pytest\monkeypatch.py:88: in resolve
    raise ImportError(f"import error in {used}: {ex}") from ex
E   ImportError: import error in iso_assistant.llm.ollama_adapter: No module named 'httpx'
============================== warnings summary ===============================
tests/integration/automation/test_iso_workflow.py::test_full_iso_workflow_invalid_chunk_overlap
  C:\projects\backup\1511\AI-ISO27001\tests\integration\automation\test_iso_workflow.py:224: PydanticDeprecatedSince20: The `copy` method is deprecated; use `model_copy` instead. See the docstring of `BaseModel.copy` for details about how to handle `include` and `exclude`. Deprecated in Pydantic V2.0 to be removed in V3.0. See Pydantic V2 Migration Guide at https://errors.pydantic.dev/2.14/migration/
    definition = definition.copy(update={"nodes": tuple(nodes)})

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
=========================== short test summary info ===========================
FAILED tests/unit/runtime/test_default_analyzer.py::test_mock_provider_fails_closed
FAILED tests/unit/runtime/test_default_analyzer.py::test_unsupported_provider_fails_closed
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_provider_builds_analyzer
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_base_url
FAILED tests/unit/runtime/test_default_analyzer.py::test_ollama_requires_model
FAILED tests/unit/runtime/test_default_analyzer.py::test_invalid_provider_value_fails_closed
FAILED tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret
FAILED tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network
ERROR tests/unit/llm/test_ollama_adapter.py
ERROR tests/unit/test_ai_provider_selection.py
ERROR tests/unit/test_config.py
ERROR tests/unit/test_e2e08_cleanup_helpers.py
ERROR tests/unit/test_e2e08_runtime_context.py
ERROR tests/unit/test_e2e08_smoke.py
ERROR tests/unit/test_e2e_harness_integrity.py
ERROR tests/unit/test_ollama_provider.py
ERROR tests/unit/test_task_05_4_ai_integrity.py
ERROR tests/unit/test_workflow_correlation.py
ERROR tests/integration/test_assessment_reports_ui.py
ERROR tests/integration/test_backup_restore_ui.py
ERROR tests/integration/test_data_integrity_ui.py
ERROR tests/integration/test_findings_review_ui.py
ERROR tests/integration/test_risk_register_ui.py
ERROR tests/integration/test_task_05_6a_streamlit_shell.py
ERROR tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py - FileNotFoundE...
ERROR tests/integration/test_task_05_6b_evidence_ui.py
ERROR tests/integration/test_ui_rbac.py
ERROR tests/integration/browser/test_backup_restore_browser_journeys.py::test_admin_backup_restore_journey
ERROR tests/integration/browser/test_backup_restore_browser_journeys.py::test_auditor_cannot_access_admin_controls
ERROR tests/integration/browser/test_streamlit_browser_smoke.py::test_browser_smoke_all_modules
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_admin_full_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_persisted_document_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_browser_journey
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_document_workspace_read_only_browser_scenario
ERROR tests/integration/browser/test_task_6_3_5_browser_journeys.py::test_rbac_and_negative_browser_scenarios
8 failed, 2145 passed, 24 skipped, 1 warning, 27 errors in 586.55s (0:09:46)
````

## Artifact: `F3_diffcheck.log`

````
git : warning: in the working copy of '.env.example', LF will be replaced by CRLF the next time Git touches it
At line:4 char:41
+ cd C:\projects\backup\1511\AI-ISO27001; git diff --check 2>&1 | Tee-O ...
+                                         ~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (warning: in the... Git touches it:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
warning: in the working copy of 'README.md', CRLF will be replaced by LF the next time Git touches it
warning: in the working copy of 'src/iso_assistant/constants.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/__init__.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/connection.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/models.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/db/repository.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/domain_config.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'src/iso_assistant/services/document_service.py', CRLF will be replaced by LF the next 
time Git touches it
warning: in the working copy of 'src/iso_assistant/services/gap_analysis.py', CRLF will be replaced by LF the next 
time Git touches it
warning: in the working copy of 'tests/unit/test_risk_service.py', CRLF will be replaced by LF the next time Git 
touches it
warning: in the working copy of 'ui/auth.py', CRLF will be replaced by LF the next time Git touches it
````

## Artifact: `F3_ruff.log`

````
python : C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
At line:4 char:177
+ ... TEXITCODE"; python -m ruff check src/iso_assistant/verification tests ...
+                 ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    + CategoryInfo          : NotSpecified: (C:\Users\home\A...dule named ruff:String) [], RemoteException
    + FullyQualifiedErrorId : NativeCommandError
 
````

## Artifact: `E2_evaluator.json`

````
{
  "overall": "BLOCKED BY ENVIRONMENT",
  "verified": [
    "G3",
    "G4",
    "G5"
  ],
  "blocked": [
    "G1",
    "G2",
    "G6",
    "G7",
    "G8",
    "G9"
  ],
  "unverified": [],
  "not_applicable": [],
  "missing_optional": [],
  "reasons": [
    "G1: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G2: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G3: verified",
    "G4: verified",
    "G5: verified",
    "G6: blocked by environment (MISSING_EXECUTABLE)",
    "G7: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G8: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "G9: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
    "overall: mandatory gate(s) blocked by environment"
  ],
  "decision": {
    "overall": "BLOCKED BY ENVIRONMENT",
    "verified": [
      "G3",
      "G4",
      "G5"
    ],
    "verified_with_limitations": [],
    "blocked": [
      "G1",
      "G2",
      "G6",
      "G7",
      "G8",
      "G9"
    ],
    "unverified": [],
    "partial": [],
    "not_applicable": [],
    "missing_optional": [],
    "reasons": [
      "G1: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
      "G2: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
      "G3: verified",
      "G4: verified",
      "G5: verified",
      "G6: blocked by environment (MISSING_EXECUTABLE)",
      "G7: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
      "G8: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
      "G9: blocked by environment (MISSING_REQUIRED_DEPENDENCY)",
      "overall: mandatory gate(s) blocked by environment"
    ]
  }
}
{
  "stats": [
    {
      "path": "src/iso_assistant/verification/capabilities.py",
      "status": "modified",
      "bytes": 16223,
      "lines": 478,
      "sha256": "8ED6AB1BF8A22B1FB1F70FB8A33D5DF2E3A91C83CEC78F2C834D8120EB93E8EC"
    },
    {
      "path": "src/iso_assistant/verification/result.py",
      "status": "modified",
      "bytes": 7356,
      "lines": 181,
      "sha256": "998FE8205565819AC87B9F8DA6EED6A8DDE249CB39747803CE58F1442C1BA7D0"
    },
    {
      "path": "tests/unit/verification/test_capabilities.py",
      "status": "modified",
      "bytes": 19480,
      "lines": 497,
      "sha256": "0588174FE10BBDFC41ECFDACFACAAE6F5DC31C3359AB27BDD5374DD825BDCAD6"
    },
    {
      "path": "tests/unit/verification/test_result.py",
      "status": "modified",
      "bytes": 11705,
      "lines": 330,
      "sha256": "CABC6A7D954E5EF595F75AB22577891D53622C8A2E5DD50C42EBE08C507FC5BD"
    },
    {
      "path": "src/iso_assistant/verification/regression.py",
      "status": "unchanged",
      "bytes": 10308,
      "lines": 299,
      "sha256": "B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E"
    },
    {
      "path": "src/iso_assistant/verification/commands.py",
      "status": "unchanged",
      "bytes": 2250,
      "lines": 61,
      "sha256": "0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149"
    },
    {
      "path": "src/iso_assistant/verification/evaluator.py",
      "status": "unchanged",
      "bytes": 7299,
      "lines": 170,
      "sha256": "E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281"
    },
    {
      "path": "src/iso_assistant/verification/__init__.py",
      "status": "unchanged",
      "bytes": 2499,
      "lines": 89,
      "sha256": "0D03EF2E25F85EC2AC33B45C1F71888BFDE0F27D20651750B34819B39DE91800"
    },
    {
      "path": "tests/unit/verification/test_regression.py",
      "status": "unchanged",
      "bytes": 14732,
      "lines": 386,
      "sha256": "8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213"
    },
    {
      "path": "tests/unit/verification/test_evaluator.py",
      "status": "unchanged",
      "bytes": 9108,
      "lines": 260,
      "sha256": "EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520"
    },
    {
      "path": "tests/unit/verification/test_catalog.py",
      "status": "unchanged",
      "bytes": 3267,
      "lines": 108,
      "sha256": "B14FBE60CB484F8997CFE680A392299CC257E04B078A9436837FF06296182FE4"
    },
    {
      "path": "tests/unit/verification/test_classifier.py",
      "status": "unchanged",
      "bytes": 3175,
      "lines": 95,
      "sha256": "DAEFA700047FE9187DEA0FBCC6F7A04EFB46D71305734B42A1089A9B7D491248"
    }
  ]
}
````

## Artifact: `SHA256_MANIFEST.txt`

````
48E5434C2A4E052A115FFC02C1000D1C96A80E3B444E2EB14852CA1F03A85F43  TASK_7_8_4_R4_COMPLETION_REPORT.md
A2B5CD793F30CA56088DC2E08DDAE0F36C6D5341216F3D4E3A1A1224C2EA01DA  TASK_7_8_4_R4_FINDINGS_REGISTER.md
AED7CE1E361BD8382B43BEB880C4A0DC7051E805005BEDE8497E59F124FE470E  TASK_7_8_4_R4_GATE_ASSESSMENT.md
B90B1C9D67226F54A55F51CE265589E32F4C588DC4600ADA0E7AB907D2CA506A  TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md
1EFBC28C0AF2407F1208E126BE9B1254D9C28D174BCC5DD14E2B7FD989344E07  TASK_7_8_4_R4_COMMAND_LOG.md
653C1CD908B1F7917BDCD09AD42F2A18CD10CB911DB23DE7E69EDA436D17D76C  TASK_7_8_4_R4_TEST_EVIDENCE.md
A88C78FFE3D3BA736E7F0F8C0CC6E33EF05F2CBA8A61EDED8BA3ACA00C4E3988  TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md
88F3BF20277B137E65424FD860E2F53448C3DFCD9C5F8D0509E2ADCD2D727D91  TASK_7_8_4_R4_GIT_STATE.md
8FF081BF2DBBF12FCC1A430514F87662D6DBE5EA44E406773479254ED1622522  TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md
3483DA73A4FB6F78E660E50AF8A731456A3B8CF0FDE257C9398270E5DC499B3C  F1_targeted.log
3A76D1556BC702607F60336A45B4D99D024110B1A7E5D46401A4DADECBE9CA33  F2_unit.log
7939676BF4A28416FEAEDF4A2F1614199D91CE115C29CC4CCA2D6695BC2DEC16  F2_integration.log
013F74B5A8CBA09A0FE55D5BE3A2C1806E5FD59449542A5D4D611709938C9FC9  F2_full.log
ADDBC1F9AAA57A9811546DF7E2BC3FE070F16DB7E5ECCB59444CA039C034E9BE  F3_diffcheck.log
9A6ED2AF7B174B6B08EF099286CABB7DFED8AB7F3F01F5E736B8DEE6457FF82D  F3_ruff.log
49BB43D8CB8C983490E8039ECAA6E28E65C517ED0BF4FC36E6B361D12F0312DD  E2_evaluator.json
````

## Artifact: `TASK_7_8_4_R4_SOURCE_MANIFEST.md`

````
# TASK 7.8.4-R4 - Source Manifest

All values recomputed from the final working tree.

| # | Repository-relative path | Status | Lines | Bytes | SHA-256 |
|---|--------------------------|--------|------:|------:|---------|
| 1 | `src/iso_assistant/verification/capabilities.py` | modified | 478 | 16223 | `8ED6AB1BF8A22B1FB1F70FB8A33D5DF2E3A91C83CEC78F2C834D8120EB93E8EC` |
| 2 | `tests/unit/verification/test_capabilities.py` | modified | 497 | 19480 | `0588174FE10BBDFC41ECFDACFACAAE6F5DC31C3359AB27BDD5374DD825BDCAD6` |
| 3 | `src/iso_assistant/verification/result.py` | unchanged | 181 | 7356 | `998FE8205565819AC87B9F8DA6EED6A8DDE249CB39747803CE58F1442C1BA7D0` |
| 4 | `src/iso_assistant/verification/regression.py` | unchanged | 299 | 10308 | `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E` |
| 5 | `src/iso_assistant/verification/commands.py` | unchanged | 61 | 2250 | `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149` |
| 6 | `src/iso_assistant/verification/evaluator.py` | unchanged | 170 | 7299 | `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281` |
| 7 | `src/iso_assistant/verification/__init__.py` | unchanged | 89 | 2499 | `0D03EF2E25F85EC2AC33B45C1F71888BFDE0F27D20651750B34819B39DE91800` |
| 8 | `tests/unit/verification/test_result.py` | unchanged | 330 | 11705 | `CABC6A7D954E5EF595F75AB22577891D53622C8A2E5DD50C42EBE08C507FC5BD` |
| 9 | `tests/unit/verification/test_regression.py` | unchanged | 386 | 14732 | `8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213` |
| 10 | `tests/unit/verification/test_evaluator.py` | unchanged | 260 | 9108 | `EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520` |
| 11 | `tests/unit/verification/test_catalog.py` | unchanged | 108 | 3267 | `B14FBE60CB484F8997CFE680A392299CC257E04B078A9436837FF06296182FE4` |
| 12 | `tests/unit/verification/test_classifier.py` | unchanged | 95 | 3175 | `DAEFA700047FE9187DEA0FBCC6F7A04EFB46D71305734B42A1089A9B7D491248` |

## Artifacts

| # | Artifact | Bytes | SHA-256 |
|---|----------|------:|---------|
| 23 | `TASK_7_8_4_R4_COMPLETION_REPORT.md` | 6951 | `48E5434C2A4E052A115FFC02C1000D1C96A80E3B444E2EB14852CA1F03A85F43` |
| 24 | `TASK_7_8_4_R4_FINDINGS_REGISTER.md` | 11244 | `A2B5CD793F30CA56088DC2E08DDAE0F36C6D5341216F3D4E3A1A1224C2EA01DA` |
| 25 | `TASK_7_8_4_R4_GATE_ASSESSMENT.md` | 3691 | `AED7CE1E361BD8382B43BEB880C4A0DC7051E805005BEDE8497E59F124FE470E` |
| 26 | `TASK_7_8_4_R4_REGRESSION_RECONCILIATION.md` | 6517 | `B90B1C9D67226F54A55F51CE265589E32F4C588DC4600ADA0E7AB907D2CA506A` |
| 27 | `TASK_7_8_4_R4_COMMAND_LOG.md` | 1503 | `1EFBC28C0AF2407F1208E126BE9B1254D9C28D174BCC5DD14E2B7FD989344E07` |
| 28 | `TASK_7_8_4_R4_TEST_EVIDENCE.md` | 1781 | `653C1CD908B1F7917BDCD09AD42F2A18CD10CB911DB23DE7E69EDA436D17D76C` |
| 29 | `TASK_7_8_4_R4_ENVIRONMENT_LIMITATIONS.md` | 1256 | `A88C78FFE3D3BA736E7F0F8C0CC6E33EF05F2CBA8A61EDED8BA3ACA00C4E3988` |
| 30 | `TASK_7_8_4_R4_GIT_STATE.md` | 2393 | `88F3BF20277B137E65424FD860E2F53448C3DFCD9C5F8D0509E2ADCD2D727D91` |
| 31 | `TASK_7_8_4_R4_SOURCE_CODE_APPENDIX.md` | 37092 | `8FF081BF2DBBF12FCC1A430514F87662D6DBE5EA44E406773479254ED1622522` |
| 32 | `F1_targeted.log` | 552 | `3483DA73A4FB6F78E660E50AF8A731456A3B8CF0FDE257C9398270E5DC499B3C` |
| 33 | `F2_unit.log` | 15338 | `3A76D1556BC702607F60336A45B4D99D024110B1A7E5D46401A4DADECBE9CA33` |
| 34 | `F2_integration.log` | 14334 | `7939676BF4A28416FEAEDF4A2F1614199D91CE115C29CC4CCA2D6695BC2DEC16` |
| 35 | `F2_full.log` | 54796 | `013F74B5A8CBA09A0FE55D5BE3A2C1806E5FD59449542A5D4D611709938C9FC9` |
| 36 | `F3_diffcheck.log` | 3638 | `ADDBC1F9AAA57A9811546DF7E2BC3FE070F16DB7E5ECCB59444CA039C034E9BE` |
| 37 | `F3_ruff.log` | 874 | `9A6ED2AF7B174B6B08EF099286CABB7DFED8AB7F3F01F5E736B8DEE6457FF82D` |
| 38 | `E2_evaluator.json` | 9034 | `49BB43D8CB8C983490E8039ECAA6E28E65C517ED0BF4FC36E6B361D12F0312DD` |
````
