# TASK 7.8.4-R7 — G1–G9 Matrix

Statuses below describe evidence available in this R7 package only. They are
not independent acceptance.

| Gate | Implementation | Tests | Evidence | Status | Limitations |
|---|---|---|---|---|---|
| G1 | Unit-test gate defined in `src/iso_assistant/verification/catalog.py` | `tests/unit` not run | [T4 log](./logs/T4_unit.log) | NOT VERIFIED | No pytest collection or outcome counts. |
| G2 | Integration-test gate defined in the catalog | `tests/integration` not run | [T5 log](./logs/T5_integration.log) | NOT VERIFIED | UI dependencies and runtime setup were not exercised. |
| G3 | Migration gate defined in the catalog | Migration tests not run | [T4 log](./logs/T4_unit.log) | NOT VERIFIED | No targeted migration execution. |
| G4 | Project-integrity gate defined in the catalog | Concurrency/integrity integration test not run | [T5 log](./logs/T5_integration.log) | NOT VERIFIED | No concurrency behavior was executed. |
| G5 | `git diff --check` gate defined in the catalog | Command ran, exit 0 | [Git diff-check log](./logs/git_diff_check.log) | VERIFIED WITH LIMITATIONS | Git does not include untracked files in this check; line-ending warnings were emitted. |
| G6 | Ruff gate defined in the catalog | `ruff check .` ran; 464 errors | [Full Ruff log](./logs/ruff_check_final.log), [R7-file Ruff log](./logs/ruff_r7_files_final.log) | PARTIAL | The R7 files pass targeted Ruff, but the full repository check exits 1. No baseline proves the other violations pre-existing. |
| G7 | Streamlit AppTest gate defined in the catalog | `tests/integration/ui` not run | [T5 log](./logs/T5_integration.log) | NOT VERIFIED | No AppTest execution. |
| G8 | Playwright browser gate defined in the catalog | `tests/integration/browser` not run | [Full regression log](./logs/full_regression_workstream_b.log) | NOT VERIFIED | No browser journey or browser availability check was executed. |
| G9 | HTTP-related gate defined in the catalog | HTTP-related unit tests not run | [T4 log](./logs/T4_unit.log) | NOT VERIFIED | No HTTP test collection or execution. |

Catalog implementation was inspected statically. Gates G1-G9 are not declared
verified merely because their definitions and test paths exist.
