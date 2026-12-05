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