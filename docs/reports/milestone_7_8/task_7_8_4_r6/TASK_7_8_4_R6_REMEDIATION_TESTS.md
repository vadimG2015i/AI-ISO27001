# TASK 7.8.4-R6 Remediation Tests

Working directory: `C:\projects\backup\1511\AI-ISO27001`.

| ID | Command | Exit | Result | Log |
|----|---------|-----:|--------|-----|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 213 passed, 3 skipped | `T1_targeted.log` |
| T2 | `python -m pytest tests/unit/verification/test_capabilities.py -q --tb=short -p no:cacheprovider` | 0 | 100 passed, 2 skipped | `T2_capabilities.log` |
| T3 | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors | `T3_unit.log` |
| T4 | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors | `T4_integration.log` |
| T5 | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2209 passed, 25 skipped, 1 warning, 27 errors (506.32s) | `T5_full.log` |
| T6 | `git diff --check` | 0 | clean | `T6_diffcheck.log` |
| T7 | `python T7_verify_package_r6.py <r5-package> --manifest ... --bundle ... --require ... --require-result` | 0 | embedded=11 external=2 problems=0 | `T7_r5.log` |
| T8 | `python -m pytest tests/unit/verification/test_t7_verifier_r6.py -q --tb=short -p no:cacheprovider` | 0 | 12 passed, 1 skipped | `T8_negative.log` |
| T9 | `ruff check src/iso_assistant/verification tests/unit/verification` | - | BLOCKED BY ENVIRONMENT (`ruff` not found; `python -m ruff` exit 1) | `T9_ruff.log` |

## New R6 tests

R6-01 (`tests/unit/verification/test_capabilities.py`): `test_r6_fallback_valid_simple`,
`..._valid_extras`, `..._valid_specifiers`, `..._valid_marker`,
`..._invalid_versions`, `..._invalid_operators`, `..._invalid_extras`,
`..._empty_marker`, `..._invalid_marker`, `..._text_after_marker`,
`..._unsupported_syntax_is_unknown`.

R6-02: `test_r6_requirement_plain_include`,
`test_r6_constraint_plain_does_not_declare`,
`test_r6_nested_requirement_inside_requirement`,
`test_r6_nested_requirement_inside_constraint_stays_constraint`,
`test_r6_nested_constraint_inside_requirement_switches_branch`,
`test_r6_constraint_context_survives_multiple_levels`,
`test_r6_constraint_chain_with_nested_requirement`, `test_r6_cyclic_includes_are_safe`,
`test_r6_missing_include_is_unknown`, `test_r6_traversal_include_is_unknown`,
`test_r6_unknown_directive_is_unknown`.

R6-03 (`tests/unit/verification/test_t7_verifier_r6.py`): 13 verifier tests
(correct package, missing embedded file, modified file, wrong SHA-256, wrong size,
absolute path, `../` traversal, symlink escape, duplicate entry, missing external
file, wrong bundle hash, missing previous result, missing required entry).

## Classification

- T3/T4: collection errors only (missing modules/artifacts), no test failures.
- T5: 8 execution failures, all `ModuleNotFoundError: httpx`; 27 errors are
  collection/setup errors from missing `httpx`/`streamlit` and missing repository
  artifacts. Not attributable to R6. No baseline exists, so pre-existing status is
  NOT VERIFIED.
- T8: symlink escape test skipped because the platform does not permit symlink
  creation; all other negative tests pass.
- T9: genuine missing executable/module, not a PowerShell artefact.
- No test was skipped, xfailed or modified to obtain a green result.

## Environment blockers

`httpx`, `streamlit`, `playwright` and `ruff` are absent. UI AppTest, browser E2E
and lint were not executed. Missing repository artifacts
(`docs.reports.evidence_05_6b_e2e_stabilization`, `sqlite_evidence`, `harness.py`)
cause the remaining collection/setup errors.