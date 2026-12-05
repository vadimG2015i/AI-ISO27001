# TASK 7.8.4-R5 Remediation Report

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| R5 status | BLOCKED BY ENVIRONMENT |
| Independent acceptance | NOT VERIFIED (not claimed) |

## Findings

| ID | Finding | Fix | Evidence | Status |
|----|---------|-----|----------|--------|
| AUD-R5-01 | Fallback accepted arbitrary marker text | Marker grammar restricted to known variables/operators/strings with `and`/`or`; version token restricted | `test_r5_fallback_*` (10) | VERIFIED |
| AUD-R5-02 | Constraint files treated as declarations | `-c`/`--constraint` parsed but never prove declaration; malformed → `UNKNOWN` | `test_r5_requirement_*`, `test_r5_constraint_*`, `test_r5_*include*` | VERIFIED |
| AUD-R5-03 | Test changes only listed by name | Full BEFORE→AFTER per test in `TASK_7_8_4_R5_REMEDIATION_DIFFS.md` | that file | VERIFIED |
| AUD-R5-04 | No final Git snapshot | Three snapshots; final after artifacts | `TASK_7_8_4_R5_REMEDIATION_GIT_STATE.md` | VERIFIED |
| AUD-R5-05 | Checksum/integrity not verifiable | Manifest + `BUNDLE_SHA256.txt` sidecar + independent recompute | `T7_manifest_check.txt` | VERIFIED |

## Command results

| Command | Exit | Result |
|---------|-----:|--------|
| `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 179 passed, 2 skipped |
| `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors |
| `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors |
| `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2175 passed, 24 skipped, 27 errors |
| `git diff --check` | 0 | clean |
| `python -m ruff check ...` | 1 | BLOCKED BY ENVIRONMENT |
| `python -m ruff --version` | 1 | BLOCKED BY ENVIRONMENT |

## Failure/error attribution

All 8 failures and 27 errors are `httpx`/`streamlit`/missing-artifact caused. Attribution to R5: not attributable (no R5 code path involved). Pre-existing status: NOT VERIFIED (no baseline).

## G1-G9

G3/G4 VERIFIED on R2 evidence; G1/G2/G6/G7/G8/G9 BLOCKED BY ENVIRONMENT; G5 VERIFIED. Overall: BLOCKED BY ENVIRONMENT.

## Blockers

`httpx`, `streamlit`, `playwright`, `ruff` absent; evidence artifacts missing. No dependency installed, no test weakened.

## Changed files

- `src/iso_assistant/verification/capabilities.py`
- `tests/unit/verification/test_capabilities.py`