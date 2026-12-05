# TASK 7.8.4-R8-R2 Tests

Environment: `.venv` (Python 3.13.14, pytest and Ruff available).

| ID | Command | Exit | Result | Log |
|----|---------|-----:|--------|-----|
| T1 | `.venv\Scripts\python.exe -m pytest tests/unit/verification/test_t7_verifier_r8_r2.py -q --tb=short -p no:cacheprovider` | 0 | 16 passed | `T1_r8_r2.log` |
| T2 | `.venv\Scripts\python.exe -m pytest tests/unit/verification/test_t7_verifier_r8_provenance.py tests/unit/verification/test_t7_verifier_r8_r1.py -q --tb=short -p no:cacheprovider` | 0 | 42 passed | `T2_existing_r8.log` |
| T3 | `.venv\Scripts\python.exe -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 4 collection errors | `T3_unit.log` |
| T4 | `.venv\Scripts\python.exe -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 1 collection error | `T4_integration.log` |
| T5 | `.venv\Scripts\python.exe -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 9 failed, 2390 passed, 23 skipped, 1 warning, 5 errors (882.30s) | `T5_full.log` |
| T6 | `git diff --check` | 0 | clean | `T6_diffcheck.log` |
| T7 | hardened verifier on real R5/R6/R6-A/R7 packages | 0/0/0/1 | R5/R6/R6-A PASS, R7 not-PASS | `T7_r5.log`, `T7_r6.log`, `T7_r6a.log`, `T7_r7.log` |
| T8 | `.venv\Scripts\ruff.exe check src/iso_assistant/verification tests/unit/verification` | 1 | 21 pre-existing errors | `T8_ruff.log` |
| T8b | `.venv\Scripts\ruff.exe check` changed files | 0 | clean | `T8_changed_files.log` |

## Classification

- T3/T4: collection errors from missing repository artifacts.
- T5: 9 failures are unrelated (AI integrity, capability declaration, R6 display-name
  assertions, UI); 5 errors are missing artifacts. Not attributable to R8-R2; no
  baseline, so pre-existing status is NOT VERIFIED.
- T8: all 21 Ruff findings are in pre-existing `src/iso_assistant/verification` files;
  the R8 verifier and new test file are clean (T8b).
- No test was skipped, xfailed or modified to mask a failure. Existing R8 tests were
  updated only to pass the now-required explicit `--manifest-format r8`.