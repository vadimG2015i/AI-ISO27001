# TASK 7.8.4-R4 Remediation Tests

Working directory: `C:\projects\backup\1511\AI-ISO27001`.

| # | Command | Exit | Result | Log |
|---|---------|-----:|--------|-----|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 159 passed, 2 skipped | `T1_targeted.log` |
| T2a | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors | `T2_unit.log` |
| T2b | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors | `T2_integration.log` |
| T2c | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2155 passed, 24 skipped, 27 errors | `T2_full.log` |
| T3a | `git diff --check` | 0 | clean | `T3_diffcheck.log` |
| T3b | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT (`No module named ruff`) | `T3_ruff.log` |

## New tests

- `test_fallback_parser_accepts_valid_requirement`
- `test_fallback_parser_rejects_trailing_garbage`
- `test_fallback_parser_rejects_malformed_extras`
- `test_fallback_parser_rejects_malformed_marker`
- `test_requirements_nested_include_is_declared`
- `test_requirements_missing_include_is_unknown`
- `test_requirements_cyclic_include_is_unknown`
- `test_requirements_unsupported_option_is_unknown`
- `test_requirements_malformed_entry_is_unknown`
- `test_requirements_include_outside_root_is_unknown`

## Classification

- T2a/T2b: collection errors only; no pass/fail totals.
- T2c: 19 collection + 8 setup = 27 errors; 8 execution failures (`httpx`); 24 skipped (4 module + 20 in-test).
- T3b: genuine missing dependency, not a PowerShell artefact.
- Pre-existing status: NOT VERIFIED (no baseline).