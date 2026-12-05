# TASK 7.8.4 Acceptance Gap Analysis - GAP-R1 Reconciliation (Read-Only)

This revision reconciles the previous gap analysis with the original specification and the primary logs. It is not an acceptance decision. No source, test, configuration, historical package or log was modified; no pytest, Ruff, T7, UI or E2E command was run; no dependency was installed; no commit, push, branch switch or destructive Git operation was performed.

## 1. Corrections relative to the previous version

1. G1 and G2 are reclassified from `BLOCKED BY ENVIRONMENT` to `NOT VERIFIED`: the exact gate commands ran, and T5 contains real FAILED tests in addition to collection errors.
2. G7 is reclassified from `BLOCKED BY ENVIRONMENT` to `NOT VERIFIED`: two AppTest cases executed and FAILED. Streamlit is installed in `.venv`; the failure is a test path defect, not a missing Streamlit package.
3. G3 and G4 are reclassified from `VERIFIED WITH LIMITATIONS` to `VERIFIED`: the R2 report contains the exact command, execution, count, result, exit code and gate mapping required by the specification. A separate raw log is not required.
4. G6 is reclassified from `NOT VERIFIED` to `PARTIAL`: T8 used `.venv\Scripts\ruff.exe` on a scoped path, not the full `ruff check .` gate; the scoped run found 20 current-tree findings.
5. G8 remains `BLOCKED BY ENVIRONMENT`, but the cause is separated into package, browser-binary, launcher/configuration and test-error categories. The materials do not confirm that Playwright or Streamlit must be installed.
6. G9 remains `NOT VERIFIED`: the specification defines the exact HTTP command, `.venv` already contains `httpx`, and no G9 run was recorded.
7. The statement that T5 was wholly environment-caused is withdrawn. The `pre-existing` label for Ruff findings is withdrawn because no baseline exists.

## 2. Classification basis

The original specification defines the gate commands in `docs/reports/milestone_7_8/task_7_8_4/TASK_7_8_4_ARCHITECTURE.md` lines 43-64 and the status rules in lines 123-140. The executable classifier is `src/iso_assistant/verification/classifier.py` lines 36-57:

- not executed and capability blocked -> `BLOCKED BY ENVIRONMENT`;
- executed and acceptance not met -> `NOT VERIFIED`, or `PARTIAL` when coverage is partial;
- executed, acceptance met, evidence and exit 0 -> `VERIFIED`.

The T5 full-regression result is `9 failed, 2390 passed, 23 skipped, 5 errors`, exit 1. It is therefore not an environment-only result. The arithmetic is consistent: 2390 + 9 + 23 + 5 = 2427 outcomes/errors. The log does not separate module-level skips from in-test skips.

## 3. G1, G2 and G7 reconciliation

| Gate | Checks actually run | FAILED | Collection/setup ERROR | Not run | Final status | Why this status follows the specification |
|---|---|---|---|---|---|---|
| G1 | T3 exact `pytest tests/unit`, exit 2; T5 full run includes the unit tree | 7 unit FAILED in T5: 1 AI-integrity, 3 capability-declaration, 3 R6 display/wording | 4 unit collection errors in T3/T5: missing `docs.reports.evidence_05_6b_e2e_stabilization` (3) and `sqlite_evidence` (1) | No clean complete unit run | `NOT VERIFIED` | The gate executed and acceptance was not met. The executed/not-accepted branch precedes any environment classification. |
| G2 | T4 exact `pytest tests/integration`, exit 2; T5 full run includes the integration tree | 2 UI FAILED in T5 (also counted under G7) | 1 integration collection error: missing `docs/reports/evidence_05_6b_e2e_stabilization/harness.py` | No clean complete integration run | `NOT VERIFIED` | The gate executed and acceptance was not met; the missing harness is an error, not a pass. |
| G7 | T5 full run includes `tests/integration/ui`; no standalone G7 run | 2 FAILED: `test_create_project_from_ui`, `test_sidebar_navigation_opens_real_pages` | None | Standalone G7 command not run | `NOT VERIFIED` | Two AppTest test bodies executed and failed. This is not a missing-package block. |

G7 detail: `tests/integration/ui/test_create_project_ui.py` line 19 sets `ROOT = Path(__file__).resolve().parents[2]`, which resolves to `tests`, and lines 53/57 load `ROOT / "ui" / "app.py"`, i.e. `tests/ui/app.py`. `tests/ui/app.py` is absent, while the real application entry point `ui/app.py` exists. The two failures are therefore a test path/fixture defect. Streamlit 1.67.0 is present in `.venv`; the actual application is not unavailable.

G1/G2 detail: T3 and T4 are exact gate commands but stop during collection. T5 is the full regression and contains the real failures listed above. The missing evidence package, `sqlite_evidence` and `harness.py` are repository-artifact problems, but they do not convert an executed run with failures into `BLOCKED BY ENVIRONMENT`.

## 4. G3 and G4 evidence sufficiency

| Gate | Primary evidence | Exact command | Executed | Count | Result | Exit | Gate link | Sufficient |
|---|---|---|---|---|---:|---:|---|---|
| G3 | `docs/reports/milestone_7_8/task_7_8_4_r2/TASK_7_8_4_R2_TEST_EVIDENCE.md` lines 119-132; R4 assessment line 9 | `python -m pytest tests/unit/test_migrations.py -q --tb=short -p no:cacheprovider` | yes, R2 | 10 | 10 passed | 0 | R4 line 9 maps R2 T4 to G3 | yes |
| G4 | same report lines 135-143; R4 assessment line 10 | `python -m pytest tests/integration/services/test_project_integrity.py -q --tb=short -p no:cacheprovider` | yes, R2 | 7 | 7 passed | 0 | R4 line 10 maps R2 T5 to G4 | yes |

The specification expects a pytest summary line and exit code, both of which are present. It does not require a separate raw log. G3 and G4 are `VERIFIED`; they are not rerun in this reconciliation and should not be rerun in the closure plan without a new reason.

## 5. G6, G8 and G9 prerequisites

### G6 - Lint

- T8 command: `.venv\Scripts\ruff.exe check src/iso_assistant/verification tests/unit/verification`; this is not the G6 command `ruff check .`.
- Interpreter: `.venv` Python 3.13.14; Ruff 0.17.4 is present at `.venv\Scripts\ruff.exe`.
- T8 result: exit 1, 20 findings in `docs/reports/milestone_7_8/task_7_8_4_r8_r2/T8_ruff.log` (18,532 bytes, SHA-256 `58787134BD52EA0CDE0ECB5766A6697543CFCD8B14D93FCB9E5270074B86B679`).
- Findings: 5 I001, 4 C408, 3 RUF013, 2 TRY004, and one each UP012, PLW1510, ISC004, BLE001, RUF022, SIM102.
- `TASK_7_8_4_R8_R2_TESTS.md` line 14 says 21 findings; the log says 20. The log is authoritative for this reconciliation.
- `T8_changed_files.log` is clean for the verifier and new R8-R2 test. The modified `test_t7_verifier_r8_provenance.py` still has ISC004 at line 58. No baseline exists, so `pre-existing` is `NOT VERIFIED`.
- Final status: `PARTIAL` because scoped lint executed, full G6 did not, and acceptance was not met.

### G8 - Browser E2E

- R4 `F2_full.log` records 8 setup errors, all `RuntimeError: Streamlit exited early` from the system Python `C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe` reporting `No module named streamlit`.
- Missing Python package: `streamlit` is absent from that system interpreter; it is present in `.venv` as Streamlit 1.67.0.
- Missing Playwright browser: not confirmed. Playwright 1.65.2 is present in `.venv`, and a browser cache exists under `%USERPROFILE%\AppData\Local\ms-playwright` with `chromium-1255` and `chromium_headless_shell-1255`; no install is declared necessary by the materials.
- Configuration/runtime problem: the browser fixtures launch the system Python rather than `.venv`, so the Streamlit runtime is unavailable to the launched application.
- E2E test errors: none. There are no assertion failures; all 8 entries are fixture setup errors.
- Final status: `BLOCKED BY ENVIRONMENT` because no browser journey test body executed and the capability check is blocked by the unavailable Streamlit runtime in the launcher interpreter.

### G9 - HTTP-related verification

- Specification command: `python -m pytest tests/unit/llm tests/unit/test_ollama_provider.py` (`TASK_7_8_4_ARCHITECTURE.md` line 55; catalog lines 358-381).
- Existing coverage: `tests/unit/llm/test_ollama_adapter.py`, `tests/unit/llm/test_openai_adapter.py`, `tests/unit/llm/test_contracts.py` and `tests/unit/test_ollama_provider.py`.
- `.venv` contains `httpx` 0.28.1. No G9 log exists in R8-R2; R4 line 15 records it as not run.
- Final status: `NOT VERIFIED` because the exact gate was not executed. No new G9 criterion is introduced.

## 6. Final G1-G9 matrix

| Gate | Final status | Primary evidence | FAILED / ERROR / BLOCKED | Evidence sufficient | Minimal next action | Prerequisite | Expected result to close |
|---|---|---|---|---|---|---|---|
| G1 | `NOT VERIFIED` | `T3_unit.log`; `T5_full.log` | 7 FAILED; 4 collection ERROR; no BLOCKED | no | Restore missing artifacts, fix the 7 unit failures, rerun exact G1 | evidence package, `sqlite_evidence`, unit fixes | exit 0, 0 failed, 0 errors |
| G2 | `NOT VERIFIED` | `T4_integration.log`; `T5_full.log` | 2 FAILED; 1 collection ERROR; no BLOCKED | no | Restore `harness.py`, fix G7 path, rerun exact G2 | harness, G7 fix | exit 0, 0 failed, 0 errors |
| G3 | `VERIFIED` | R2 report lines 119-132; R4 line 9 | none | yes | none; preserve evidence | none | already met |
| G4 | `VERIFIED` | R2 report lines 135-143; R4 line 10 | none | yes | none; preserve evidence | none | already met |
| G5 | `VERIFIED` | `T6_diffcheck.log`; R4 `F3_diffcheck.log` | none | yes | none; preserve evidence | none | already met |
| G6 | `PARTIAL` | `T8_ruff.log`; `T8_changed_files.log` | 20 findings; no BLOCKED | no for full gate | Run exact `ruff check .` with `.venv`, fix or baseline findings, rerun | `.venv` Ruff | exit 0, 0 findings |
| G7 | `NOT VERIFIED` | `T5_full.log`; UI test lines 19, 53/57 | 2 FAILED; no ERROR; no BLOCKED | no | Fix AppTest path to load `ui/app.py`, rerun exact G7 | test path fix; Streamlit present | exit 0, all AppTest pass |
| G8 | `BLOCKED BY ENVIRONMENT` | R4 `F2_full.log`; R4 assessment line 14 | 0 FAILED; 8 setup ERROR; BLOCKED | no | Run exact G8 with `.venv`, confirm browser binary, fix launcher configuration | `.venv` Streamlit/Playwright; browser binary confirmation | exit 0, all browser journeys pass |
| G9 | `NOT VERIFIED` | specification lines 55, 358-381; no run log | none; no BLOCKED | no | Run exact G9 with `.venv`, save log | `.venv` `httpx` | exit 0, all HTTP tests pass |

All nine gates are mandatory. G3, G4 and G5 are the only currently satisfied mandatory gates.

## 7. Minimal sequential closure plan

| Task | Goal | Gates | Expected changes | Required checks | Completion criterion |
|---|---|---|---|---|---|
| C1 | Restore missing test artifacts without touching historical packages | G1, G2 | Restore `docs/reports/evidence_05_6b_e2e_stabilization` package and `sqlite_evidence`; restore `docs/reports/evidence_05_6b_e2e_stabilization/harness.py` | Path checks; exact G1/G2 after C2/C3 | artifacts importable; no collection error from these paths |
| C2 | Fix G7 AppTest path defect | G7, G2 | Correct `ROOT` resolution in `tests/integration/ui/test_create_project_ui.py` and `test_navigation_ui.py` so AppTest loads `ui/app.py` | exact G7 | all AppTest cases pass, exit 0 |
| C3 | Fix G1 unit failures | G1 | Correct AI-integrity expectation, capability-declaration expectations, and R6 display/wording assertions without weakening tests | exact G1 | exit 0, 0 failed, 0 errors |
| C4 | Close G6 full lint | G6 | Run `.venv\Scripts\ruff.exe check .`; fix or formally baseline all findings; keep logs | exact G6 | exit 0, 0 findings |
| C5 | Close G8 browser E2E | G8 | Run exact G8 with `.venv`; confirm Playwright browser binary; correct launcher configuration if needed | exact G8 | exit 0, all browser journeys pass |
| C6 | Close G9 HTTP verification | G9 | Run exact G9 with `.venv`; save summary and exit code | exact G9 | exit 0, all HTTP tests pass |
| C7 | Final mandatory-gate evaluation | G1-G9 | Preserve G3/G4/G5 evidence; rerun only gates changed after C1-C6; run the evaluator over all nine results | evaluator; log inventory | all mandatory gates satisfied; no acceptance claim before that point |

C1, C2 and C3 are independent and must not be merged. C4, C5 and C6 are independent. C7 is the final reconciliation step, not a substitute for the individual gate runs.

## 8. Reconciliation answers

1. Confirmed: G3, G4, G5.
2. Implemented but not fully verified: none; G6 is `PARTIAL`.
3. Environment-blocked: G8 only.
4. Real FAILED: G1 (7 unit failures) and G2/G7 (2 UI failures).
5. Insufficient evidence: G1, G2, G6, G7, G8, G9.
6. Corrections: G1/G2/G7 are not environment-blocked; G3/G4 do not need raw logs; G6 is partial and not fully verified; Ruff findings are not proven pre-existing; G8 has no E2E assertion failures; G9 has an exact specification command.
7. Minimal plan: C1-C7 above; preserve confirmed results and do not rerun G3/G4/G5 without cause.

TASK 7.8.4 is not accepted.

## 9. Integrity

- Report path: `docs/reports/milestone_7_8/task_7_8_4_final_audit/TASK_7_8_4_ACCEPTANCE_GAP_ANALYSIS.md`
- Report size: 013486 bytes
- SHA-256 (canonical body with the 64-character hash field zeroed): c8eaf75fcaaa5d1c8dcf26451de49501f63047c5cd8a26491412512d71bf2fdc
- Git branch: `feature/document-ingestion`
- Git HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Staged: 0; modified tracked: 40; untracked: 1,573
- No source or test file was modified; no pytest, Ruff, T7, UI or E2E check was run; no dependency was installed.
- No commit, push, branch switch or destructive Git operation was performed.