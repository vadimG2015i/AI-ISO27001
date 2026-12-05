# TASK 7.8.2-R1 — Verification Appendix

Raw artifacts in `appendices/`: `C1_targeted.txt`, `C2_full_regression.txt`,
`C3_failure_details.txt`, `C4_collect_only.txt`.

## Commands and exit codes

| Command | Exit | Result |
|---------|------|--------|
| `pytest tests/unit/ui/test_runtime.py tests/unit/ui/test_context.py tests/unit/ui/test_navigation_targets.py tests/unit/ui/test_compliance_workspace_helpers.py -q -p no:cacheprovider` | 0 | 55 passed |
| `pytest tests/unit tests/integration -q --continue-on-collection-errors --tb=line -p no:cacheprovider` | 1 | 8 failed, 1985 passed, 21 skipped, 27 errors |
| `pytest tests/unit tests/integration --collect-only -q --continue-on-collection-errors --tb=line -p no:cacheprovider` | 1 | 2019 collected, 19 errors |
| `python -m py_compile ui/runtime.py ui/context.py ui/auth.py ui/navigation.py` | 0 | syntax OK |
| `python -m ruff --version` | — | BLOCKED (not installed) |

## Counts

| Metric | Value |
|--------|-------|
| Collected | 2019 |
| Passed | 1985 |
| Skipped | 21 |
| Failed | 8 |
| Errors | 27 |
| Deselected | 0 |
| Exit code | 1 |

## Failure/error classification

See `TASK_7_8_2_R1_COMPLETION_REPORT.md` §10. Summary:

- 8 failures → DEPENDENCY_MISSING (`httpx`), proven by `ModuleNotFoundError`.
- 27 errors → 22 DEPENDENCY_MISSING (`httpx`/`streamlit`), 5 UNKNOWN_UNVERIFIED
  (missing repo evidence path / `sqlite_evidence` / `harness.py`).
- 0 TASK_REGRESSION.
- 0 PRE_EXISTING_CONFIRMED (no baseline).

## Comparison with TASK 7.8.2 output

TASK 7.8.2: `8 failed, 1974 passed, 21 skipped, 27 errors`.
R1: `8 failed, 1985 passed, 21 skipped, 27 errors` (+11 passed from new tests).
Failure/error identities are unchanged.

## Static checks

`py_compile` exit 0. Ruff BLOCKED. No type checker configured.