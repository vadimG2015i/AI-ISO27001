# R8-R2 Compact Independent Audit Extract

Read-only extract for independent audit. No code, test, log or report was modified; no test, Ruff or T7 run was executed.

## A. Implementation changes

File: `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py` (40,836 bytes, SHA-256 `079ADCD6EDD81C353A31B8B6C961C482425F8BECDEE8D20913F3BE21F3A73135`).

### A1. Unknown manifest rejected

Lines 351-362:

```python
def resolve_result_format(manifest_name: str, override: str = "auto") -> str | None:
    if override != "auto":
        return override if override in SUPPORTED_RESULT_FORMATS else None
    name = Path(manifest_name).name
    if name in LEGACY_RESULT_FORMATS:
        return LEGACY_RESULT_FORMATS[name]
    if name == R8_MANIFEST_NAME:
        return "r8"
    return None
```

BEFORE (line 715): `result_format = LEGACY_RESULT_FORMATS.get(Path(manifest_name).name, "r8")`.

AFTER (lines 730-734):

```python
resolved_format = resolve_result_format(manifest_name, manifest_format or "auto")
if resolved_format is None:
    return [f"MISMATCH unsupported manifest format: {manifest_name}"], 0, 0, False
```

Result: unknown names exit non-zero with `unsupported manifest format`; no R8 fallback.

### A2. Explicit `--manifest-format`

Line 944 adds the CLI option; line 730 passes it to the resolver. `auto` resolves only the four legacy names and `TASK_7_8_4_R8_MANIFEST.txt`.

### A3. `--result` actually used

Lines 778-781 replace `T7_result.txt` in the required set with the requested name; lines 787-795 expect EXTERNAL for the resolved result key. Lines 894-910 resolve the target and create the temporary file in `target.parent`:

```python
target, reason = resolve_entry(root, result_name)
...
descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=".T7_result.", suffix=".tmp")
...
os.replace(temporary, target)
```

### A4. Backup, rollback, no false PASS

Line 1009: `backup = target.read_bytes() if target.is_file() else None`.

Lines 1048-1066:

```python
if final_problems:
    if backup is None:
        target.unlink(missing_ok=True)
    else:
        _atomic_write_result(root, args.result, backup.decode("utf-8"))
    print("final_result=ROLLED_BACK")
    print("exit=1")
    return 1
print("final_result=PASS")
```

Write errors print `result write failed` and exit 1 before any final PASS. Final failure restores the previous result (or removes a new file) and never prints PASS.

## B. Regression tests

File: `tests/unit/verification/test_t7_verifier_r8_r2.py` (9,769 bytes, SHA-256 `DF0948068A56BBDA00B1EF7FD2A21BD004BEE9A9D78339FDF27984E0147E15B8`). T1: 16 passed.

| Test | Checked behaviour | Result |
|---|---|---|
| `test_r5_legacy_result_accepted` | R5 historical result accepted | PASS |
| `test_r6_legacy_result_accepted` | R6 historical result accepted | PASS |
| `test_r6a_legacy_result_accepted` | R6-A historical result accepted | PASS |
| `test_r7_not_run_is_not_pass` | R7 NOT RUN rejected | PASS |
| `test_r8_result_accepted` | R8 generation accepted | PASS |
| `test_unknown_manifest_rejected` | unknown manifest rejected | PASS |
| `test_unknown_format_never_pass` | unknown format never PASS | PASS |
| `test_r8_manifest_with_legacy_result_rejected` | mixed format rejected | PASS |
| `test_legacy_manifest_with_r8_result_rejected` | mixed format rejected | PASS |
| `test_custom_result_path_is_used` | custom `--result` used | PASS |
| `test_bootstrap_failure_does_not_pass` | bootstrap failure no PASS | PASS |
| `test_atomic_write_failure_leaves_no_partial` | write failure no partial file | PASS |
| `test_final_failure_rolls_back_previous_result` | final failure restores previous PASS | PASS |
| `test_stale_manifest_hash_detected` | stale manifest hash detected | PASS |
| `test_stale_bundle_hash_detected` | stale bundle hash detected | PASS |
| `test_repeated_generation_succeeds` | repeat generation final PASS | PASS |

Critical scenarios: unknown manifest (test 6), custom `--result` (10), bootstrap failure (11), atomic write failure (12), final failure (13), existing PASS preservation (13), stale manifest (14), stale bundle (15), successful generation (16). All are covered.

## C. Gates T1-T8

| ID | Command | Exit | Passed | Failed | Errors | Skipped | Status |
|---|---|---:|---:|---:|---:|---:|---|
| T1 | `.venv\Scripts\python.exe -m pytest tests/unit/verification/test_t7_verifier_r8_r2.py -q --tb=short -p no:cacheprovider` | 0 | 16 | 0 | 0 | 0 | PASS |
| T2 | `.venv\Scripts\python.exe -m pytest tests/unit/verification/test_t7_verifier_r8_provenance.py tests/unit/verification/test_t7_verifier_r8_r1.py -q --tb=short -p no:cacheprovider` | 0 | 42 | 0 | 0 | 0 | PASS |
| T3 | `.venv\Scripts\python.exe -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 0 | 0 | 4 | 0 | BLOCKED |
| T4 | `.venv\Scripts\python.exe -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 0 | 0 | 1 | 0 | BLOCKED |
| T5 | `.venv\Scripts\python.exe -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 2390 | 9 | 5 | 23 | BLOCKED |
| T6 | `git diff --check` | 0 | - | 0 | 0 | 0 | PASS |
| T7 | hardened verifier on R5/R6/R6-A/R7 | 0/0/0/1 | - | - | - | - | MIXED |
| T8 | `.venv\Scripts\ruff.exe check src/iso_assistant/verification tests/unit/verification` | 1 | - | 20 | 0 | 0 | BLOCKED |
| T8b | `.venv\Scripts\ruff.exe check` changed files | 0 | - | 0 | 0 | 0 | PASS |

T3 log `T3_unit.log` (3,542 bytes, SHA-256 `B399C2CE…491EC8`): 4 collection errors in `test_e2e08_cleanup_helpers.py`, `test_e2e08_runtime_context.py`, `test_e2e08_smoke.py`, `test_e2e_harness_integrity.py`.

T4 log `T4_integration.log` (921 bytes, SHA-256 `89723502…A42C353C93`): 1 error, `test_task_05_6b_e2e_08c2_valid_pdf.py`, `FileNotFoundError` for `docs.reports.evidence_05_6b_e2e_stabilization\harness.py`.

T5 log `T5_full.log` (20,341 bytes, SHA-256 `01851E63…E2D9F1691A9`): 9 failures in AI integrity, capability declaration, R6 display-name assertions and UI; 5 collection errors from missing artifacts. No baseline exists, so pre-existing status is NOT VERIFIED.

T8 full log `T8_ruff.log` (18,532 bytes, SHA-256 `58787134…74B86B679`): 20 errors, all in pre-existing `src/iso_assistant/verification/{__init__,capabilities,evaluator,result}.py` and pre-existing test files. Changed files log `T8_changed_files.log` (23 bytes, SHA-256 `E0AF5E08…B4C928B565EEF4DD`): `All checks passed!`.

## D. Historical compatibility

| Stage | Command (verifier + package) | Exit | embedded | external | problems | Result |
|---|---|---:|---:|---:|---:|---|
| R5 | `T7_verify_package_r8.py docs/reports/milestone_7_8/task_7_8_4_r5 --manifest TASK_7_8_4_R5_REMEDIATION_MANIFEST.txt --bundle TASK_7_8_4_R5_REMEDIATION_COMPLETE_BUNDLE.md` | 0 | 11 | 2 | 0 | PASS |
| R6 | `… task_7_8_4_r6 --manifest TASK_7_8_4_R6_MANIFEST.txt --bundle TASK_7_8_4_R6_COMPLETE_BUNDLE.md` | 0 | 14 | 2 | 0 | PASS |
| R6-A | `… task_7_8_4_r6_a --manifest TASK_7_8_4_R6_A_MANIFEST.txt --bundle TASK_7_8_4_R6_A_COMPLETE_BUNDLE.md` | 0 | 29 | 2 | 0 | PASS |
| R7 | `… task_7_8_4_r7 --manifest TASK_7_8_4_R7_MANIFEST.txt --bundle TASK_7_8_4_R7_COMPLETE_BUNDLE.md` | 1 | 24 | 2 | 1 | NOT VERIFIED |

Logs: `T7_r5.log` (64 bytes, `A05FF43B…4F92F81E`), `T7_r6.log` (64 bytes, `DD1AC3BA…F1AA58FE`), `T7_r6a.log` (65 bytes, `5FE1706B…B63BE0D0F8`), `T7_r7.log` (125 bytes, `4BF14A84…0B75B496C7`).

R5/R6/R6-A historical results contain no manifest/bundle SHA-256. R7 is `STATUS=NOT RUN` and is not a successful verification.

## E. Git and integrity

- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Staged: 0; modified tracked: 40 (pre-existing); untracked: 1,569; status lines: 229
- Changed sources/tests: `docs/reports/milestone_7_8/task_7_8_4_r8/T7_verify_package_r8.py`, `tests/unit/verification/test_t7_verifier_r8_r2.py`, `tests/unit/verification/test_t7_verifier_r8_provenance.py` (explicit `--manifest-format r8`)
- No commit/push; no branch switch; historical R5/R6/R6-A/R7 packages not modified.

Hashes:

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `TASK_7_8_4_R8_R2_COMPLETION_REPORT.md` | - | NOT AVAILABLE |
| `TASK_7_8_4_R8_R2_REPORT.md` | 2,105 | `F5E9BBC7…8F5EF89A` |
| `TASK_7_8_4_R8_R2_TESTS.md` | 2,112 | `395C4E93…9FB889F2093EC` |
| `TASK_7_8_4_R8_R2_DIFFS.md` | 1,883 | `E68A7113…DCAF5B555A6B5` |
| `TASK_7_8_4_R8_R2_GIT_STATE.md` | 1,534 | `8A605C2B…6EE1FC2FE045EC` |
| `TASK_7_8_4_R8_R2_COMPLETE_BUNDLE.md` | 128,835 | `CF5AC18F…EFE1B17E93` |
| `BUNDLE_SHA256.txt` | 131 | `990A0A3D…F27EFF47695FF` |
| `T7_result.txt` | 639 | `DAA2C2AB…E197F0B7787` |
| `T7_r8r2.log` | 256 | `12A81AEB…C34ED84E9B` |
| verifier (R8 and R8-R2 copy) | 40,836 | `079ADCD6…F3BE21F3A73135` |
| `test_t7_verifier_r8_r2.py` | 9,769 | `DF094806…4E0147E15B8` |
| `test_t7_verifier_r8_provenance.py` | 14,946 | `5ACDCBB0…838EB2B80F7` |
| `test_t7_verifier_r8_r1.py` | 8,582 | `E31ED4E7…3CD9B4D9F2D7` |

Generation/final log `T7_r8r2.log` relevant lines: `mode=BOOTSTRAP_ONLY`, `result_written=T7_result.txt`, `mode=FINAL`, `final_result=PASS`, `result_format=r8`, `exit=0`.

## F. Open limitations

- T3/T4/T5 collection errors from missing repository artifacts; no baseline, so pre-existing status NOT VERIFIED.
- T5 9 failures unrelated to R8-R2; no baseline.
- T8 20 pre-existing Ruff errors; changed files clean.
- Historical R5/R6/R6-A results lack SHA-256 binding; R7 has no successful run.
- `TASK_7_8_4_R8_R2_COMPLETION_REPORT.md` NOT AVAILABLE.
- Independent acceptance is not claimed; TASK 7.8.4 is not declared accepted.