# TASK 7.8.3 — Verification Appendix

Raw artifacts in `appendices/`: `C1_full_regression.txt`, `C2_targeted.txt`,
`C3_apptest.txt`.

## Commands and exit codes

| Command | Exit | Result |
|---------|------|--------|
| `pytest tests/unit/ui/test_context_isolation.py tests/unit/ui/test_context.py tests/unit/ui/test_navigation_targets.py tests/unit/ui/test_runtime.py -q -p no:cacheprovider` | 0 | 57 passed |
| `pytest tests/integration/ui/test_project_switch_isolation_apptest.py -q -p no:cacheprovider` | 0 | 1 skipped (streamlit missing) |
| `pytest tests/unit tests/integration -q --continue-on-collection-errors --tb=line -p no:cacheprovider` | 1 | 8 failed, 1996 passed, 22 skipped, 27 errors |
| `python -m ruff --version` | — | BLOCKED (not installed) |

## Counts (full regression)

| Metric | Value |
|--------|-------|
| Passed | 1996 |
| Skipped | 22 |
| Failed | 8 |
| Errors | 27 |
| Exit code | 1 |

## Classification

- 8 failures → DEPENDENCY_MISSING (`httpx`), proven by `ModuleNotFoundError`.
- 27 errors → 22 DEPENDENCY_MISSING (`httpx`/`streamlit`), 5 UNKNOWN_UNVERIFIED
  (missing repo evidence path / `sqlite_evidence` / `harness.py`).
- 0 TASK_REGRESSION.

Identities are unchanged from TASK 7.8.2-R1.

## Gate status

| Gate | Status |
|------|--------|
| Unit tests | VERIFIED — 57 passed |
| UI AppTest | BLOCKED BY ENVIRONMENT — test present, skipped |
| Ruff | BLOCKED BY ENVIRONMENT |
| Browser E2E | BLOCKED BY ENVIRONMENT |

No gate is reported as VERIFIED without execution.