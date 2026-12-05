# TASK 7.8.2 — Verification Appendix

Raw artifacts in `task_7_8_2_appendices/`: `C1_full_regression.txt`,
`B1_git_status_final.txt`, `B2_git_diffstat.txt`.

## Commands and results

| Command | Result |
|---------|--------|
| `pytest tests/unit/ui/test_runtime.py tests/unit/ui/test_context.py tests/unit/ui/test_navigation_targets.py tests/unit/ui/test_compliance_workspace_helpers.py -q` | 44 passed |
| `pytest tests/unit tests/integration -q --continue-on-collection-errors --tb=no -p no:cacheprovider` | 8 failed, 1974 passed, 21 skipped, 27 errors |
| `git diff --check` | exit 0 |
| `python -m ruff --version` | BLOCKED (not installed) |
| `importlib.util.find_spec("streamlit")` | None (BLOCKED) |
| `importlib.util.find_spec("playwright")` | None (BLOCKED) |

## Classification

| Category | Count | Status |
|----------|-------|--------|
| Passed | 1974 | PASSED |
| Failed | 8 | BLOCKED BY ENVIRONMENT (`httpx`) |
| Skipped | 21 | SKIPPED |
| Errors | 27 | BLOCKED BY ENVIRONMENT (`streamlit`/`playwright`) |
| Lint | — | BLOCKED BY ENVIRONMENT (`ruff`) |
| Browser/AppTest | — | NOT EXECUTED (dependencies missing) |

## Git preservation

| Item | Before | After |
|------|--------|-------|
| Branch | `feature/document-ingestion` | `feature/document-ingestion` |
| HEAD | `6616788c…` | `6616788c…` |
| Status lines | 1216 | 1230 |
| Delta | — | only new 7.8.2 artifacts |

No commit, push, branch change, deletion, overwrite, reset, clean, checkout or
stash. No source/test modification outside the task scope.

## Baseline

Pre-change regression baseline: NOT VERIFIED (no pre-change commit; unchanged from
R1 reconciliation).