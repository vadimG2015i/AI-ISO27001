# TASK 7.8.4-R8-R1 Tests

Working directory: `C:\projects\backup\1511\AI-ISO27001`.

| ID | Command | Exit | Result | Log |
|----|---------|-----:|--------|-----|
| T1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 1 | 3 failed, 266 passed, 6 skipped | `T1_targeted.log` |
| T2 | `python -m pytest tests/unit/verification/test_t7_verifier_r8_provenance.py tests/unit/verification/test_t7_verifier_r8_r1.py -q --tb=short -p no:cacheprovider` | 0 | 42 passed | `T2_r8_verifier.log` |
| T3 | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors | `T3_unit.log` |
| T4 | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors | `T4_integration.log` |
| T5 | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 11 failed, 2262 passed, 28 skipped, 1 warning, 27 errors (591.14s) | `T5_full.log` |
| T6 | `git diff --check` | 0 | clean | `T6_diffcheck.log` |
| T7 | hardened verifier on R5, R6, R6-A, R7 and R8-R1 packages | 0/0/0/1/0 | R5 PASS, R6 PASS, R6-A PASS, R7 not-PASS, R8-R1 PASS | `T7_r5.log`, `T7_r6.log`, `T7_r6a.log`, `T7_r7.log`, `T7_r8r1.log` |
| T8 | `python -m pytest tests/unit/verification/test_t7_verifier_r8_r1.py -q --tb=short -p no:cacheprovider` | 0 | 14 passed | `T8_negative.log` |
| T9 | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT (`No module named ruff`) | `T9_ruff.log` |

## New R8-R1 tests

`tests/unit/verification/test_t7_verifier_r8_r1.py` (14 tests): R5/R6/R6-A valid
legacy results, R7 NOT RUN record, invalid R5 result, R8 result generation,
legacy manifest with R8 result, R8 manifest with legacy result, unknown manifest
with legacy result, missing result, generation success/binding, generation refusal
on corrupted artifact and wrong sidecar, binding break after manifest change.

## Classification

- T1: 3 failures are in `test_t7_verifier_r6.py` and concern lower-cased section
  names in diagnostics. They do not involve the R8 verifier or R8-R1 code. No
  baseline exists, so pre-existing status is NOT VERIFIED.
- T3/T4: collection errors only.
- T5: 8 failures are `ModuleNotFoundError: httpx`; 3 are the same R6 verifier
  display-name failures; 27 errors are missing `httpx`/`streamlit` and missing
  repository artifacts. Not attributable to R8-R1; no baseline.
- T7 R7: expected non-PASS because the historical R7 record is `STATUS=NOT RUN`.
- T9: genuine missing module.
- No test was skipped, xfailed or modified to obtain a green result.

## Environment blockers

`httpx`, `streamlit`, `playwright` and `ruff` are absent. UI AppTest, browser E2E
and lint were not executed. Missing repository artifacts cause the remaining
collection/setup errors.