# TASK 7.8.4-R5 Remediation Tests

Working directory: `C:\projects\backup\1511\AI-ISO27001`.

| # | Command | Exit | Result | Log |
|---|---------|-----:|--------|-----|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 179 passed, 2 skipped | `T1_targeted.log` |
| T2 | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors | `T2_unit.log` |
| T3 | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors | `T3_integration.log` |
| T4 | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2175 passed, 24 skipped, 27 errors | `T4_full.log` |
| T5 | `git diff --check` | 0 | clean | `T5_diffcheck.log` |
| T6 | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT | `T6_ruff.log` |
| T6b | `python -m ruff --version` | 1 | BLOCKED BY ENVIRONMENT | `T6_ruff.log` |

## R5 test mapping

| Requirement | Tests |
|-------------|-------|
| R5-01 valid plain/extras/specifier/marker | `test_r5_fallback_plain_name`, `..._valid_extras`, `..._valid_specifiers`, `..._valid_marker` |
| R5-01 invalid marker/empty marker/extras/specifier/trailing | `test_r5_fallback_invalid_marker`, `..._empty_marker`, `..._invalid_extras`, `..._invalid_specifier`, `..._trailing_text` |
| R5-01 packaging absent | `test_r5_fallback_without_packaging_malformed`, `test_fallback_parser_*` |
| R5-02 `-r`/`--requirement` | `test_r5_requirement_short_include`, `test_r5_requirement_long_include`, `test_r5_nested_requirements_include` |
| R5-02 `-c`/`--constraint` | `test_r5_constraint_short_does_not_declare`, `test_r5_constraint_long_does_not_declare` |
| R5-02 cycle/missing/outside/unknown/malformed | `test_r5_cyclic_requirements_include`, `test_r5_missing_requirements_include`, `test_r5_include_outside_root`, `test_r5_unknown_directive`, `test_r5_malformed_requirements_line` |

## Classification

- T2/T3: collection errors only.
- T4: 19 collection + 8 setup = 27 errors; 8 execution failures (`httpx`); 24 skipped (4 module + 20 in-test). Not attributable to R5; pre-existing status NOT VERIFIED.
- T6: genuine missing module, not a PowerShell artefact.

## T7 - independent integrity check

| ID | Command | Result |
|----|---------|--------|
| T7 | `python T7_verify_package.py` | see `T7_result.txt` and `T7_manifest_check.txt` |

T7 recomputes SHA-256 and size from disk for every embedded manifest entry, checks that each embedded artifact appears verbatim in the bundle, verifies the manifest is embedded verbatim, and verifies the sidecar bundle name, SHA-256 and byte size. Exit code 0 only on full match; any mismatch prints a separate `MISMATCH ...` line and exits 1.

Structural note: the sidecar and the T7 result contain the bundle SHA-256, so they cannot be embedded in the bundle without a recursive checksum. They are listed in the manifest as `EXTERNAL` entries (path and role, no hash) and their values are self-evident in `BUNDLE_SHA256.txt` and `T7_result.txt`. The manifest itself is excluded from its own hash calculation.

## Environment blockers

`httpx`, `streamlit`, `playwright` and `ruff` are absent; UI AppTest, browser E2E and lint were not executed. Missing repository artifacts (`docs.reports.evidence_05_6b_e2e_stabilization`, `sqlite_evidence`, `harness.py`) cause the remaining collection/setup errors. No baseline exists, so pre-existing status is NOT VERIFIED. No test was skipped, xfailed or modified to obtain a green result.